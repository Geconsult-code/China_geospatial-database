from pathlib import Path
import geopandas as gpd
from osgeo import gdal

gdal.UseExceptions()
RAW_VEC = Path("data/raw/vectors")
RAW_RAS = Path("data/raw/rasters")
GEODB_PATH = Path("data/china_spatiotemporal.gpkg")
CHINA_ALBERS_PROJ4 = "+proj=aea +lat_1=25 +lat_2=47 +lat_0=0 +lon_0=105 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"

def ingest_vectors_to_geodb():
    camadas_vetoriais = {
        "adm1_provincias": RAW_VEC / "china_adm1.geojson",
        "adm2_prefeituras": RAW_VEC / "china_adm2.geojson",
        "ecorregioes_resolve": RAW_VEC / "china_ecoregions_resolve2017.gpkg",
    }
    wdpa_shps = list((RAW_VEC / "wdpa_chn").glob("*polygons*.shp"))
    if wdpa_shps:
        camadas_vetoriais["areas_protegidas_wdpa"] = wdpa_shps[0]

    for layer_name, file_path in camadas_vetoriais.items():
        if not file_path.exists():
            print(f"[PULADO] Arquivo nao encontrado: {file_path}")
            continue
        print(f"Processando vetor -> {layer_name}...")
        gdf = gpd.read_file(file_path)
        gdf["geometry"] = gdf["geometry"].make_valid()
        gdf_proj = gdf.to_crs(CHINA_ALBERS_PROJ4)
        gdf_proj["area_ha"] = (gdf_proj.geometry.area / 10000.0).round(2)
        gdf_proj.to_file(GEODB_PATH, layer=layer_name, driver="GPKG")
        print(f"  [OK] Camada '{layer_name}' adicionada ({len(gdf_proj)} feicoes)")

def ingest_rasters_to_geodb():
    rasters = list(RAW_RAS.glob("*.tif"))
    if not rasters:
        print("[AVISO] Nenhum arquivo .tif encontrado em data/raw/rasters/.")
        return
    for tif_path in rasters:
        layer_name = tif_path.stem.lower()
        temp_reproj = RAW_RAS / f"_tmp_{layer_name}_albers.tif"
        print(f"Reprojetando raster -> {layer_name}...")
        gdal.Warp(str(temp_reproj), str(tif_path), dstSRS=CHINA_ALBERS_PROJ4, resampleAlg="near", creationOptions=["COMPRESS=LZW", "TILED=YES"])
        print(f"Gravando raster '{layer_name}' no Geodatabase...")
        gdal.Translate(str(GEODB_PATH), str(temp_reproj), format="GPKG", creationOptions=[f"RASTER_TABLE={layer_name}", "APPEND_SUBDATASET=YES", "TILE_FORMAT=PNG"])
        ds = gdal.Open(f"GPKG:{GEODB_PATH}:{layer_name}", gdal.GA_Update)
        ds.BuildOverviews("NEAREST", [2, 4, 8, 16, 32])
        ds = None
        temp_reproj.unlink(missing_ok=True)
        print(f"  [OK] Raster '{layer_name}' integrado ao GeoPackage.")

if __name__ == "__main__":
    print(f"=== Construindo Geodatabase Espaco-Temporal: {GEODB_PATH} ===")
    ingest_vectors_to_geodb()
    ingest_rasters_to_geodb()
    print("\nConcluido!")
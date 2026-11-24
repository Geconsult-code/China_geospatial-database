from pathlib import Path
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.warp import Resampling, calculate_default_transform, reproject

RAW_VEC = Path("data/raw/vectors")
RAW_RAS = Path("data/raw/rasters")
PROC_RAS = Path("data/processed_rasters")
PROC_RAS.mkdir(parents=True, exist_ok=True)
GEODB_PATH = Path("data/china_spatiotemporal.gpkg")

CHINA_ALBERS_PROJ4 = (
    "+proj=aea +lat_1=25 +lat_2=47 +lat_0=0 +lon_0=105 "
    "+x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
)


def ingest_vectors_to_geodb():
    camadas_vetoriais = {
        "adm1_provincias": RAW_VEC / "china_adm1.geojson",
        "adm2_prefeituras": RAW_VEC / "china_adm2.geojson",
        "ecorregioes_resolve": RAW_VEC / "china_ecoregions_resolve2017.gpkg",
    }

    wdpa_files = list(RAW_VEC.glob("*wdpa*.gpkg")) + list(
        (RAW_VEC / "wdpa_chn").glob("*polygons*.shp")
    )
    if wdpa_files:
        camadas_vetoriais["areas_protegidas_wdpa"] = wdpa_files[0]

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


def reproject_rasters_albers():
    rasters = list(RAW_RAS.glob("*.tif"))
    if not rasters:
        print("[AVISO] Nenhum arquivo .tif encontrado em data/raw/rasters/.")
        return

    for tif_path in rasters:
        out_path = PROC_RAS / f"{tif_path.stem.lower()}_albers.tif"
        print(f"Reprojetando raster -> {out_path.name}...")

        with rasterio.open(tif_path) as src:
            transform, width, height = calculate_default_transform(
                src.crs, CHINA_ALBERS_PROJ4, src.width, src.height, *src.bounds
            )
            kwargs = src.meta.copy()
            kwargs.update(
                {
                    "crs": CHINA_ALBERS_PROJ4,
                    "transform": transform,
                    "width": width,
                    "height": height,
                    "compress": "lzw",
                    "tiled": True,
                }
            )

            with rasterio.open(out_path, "w", **kwargs) as dst:
                for i in range(1, src.count + 1):
                    reproject(
                        source=rasterio.band(src, i),
                        destination=rasterio.band(dst, i),
                        src_transform=src.transform,
                        src_crs=src.crs,
                        dst_transform=transform,
                        dst_crs=CHINA_ALBERS_PROJ4,
                        resampling=Resampling.nearest,
                    )

        print(f"  [OK] Raster salvo em: {out_path}")


if __name__ == "__main__":
    print(f"=== Construindo Geodatabase Espaco-Temporal: {GEODB_PATH} ===")
    ingest_vectors_to_geodb()
    reproject_rasters_albers()
    print("\nConcluido! Vetores em 'data/china_spatiotemporal.gpkg' e rasters em 'data/processed_rasters/'.")
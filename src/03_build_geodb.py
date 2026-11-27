import math
from pathlib import Path

import geopandas as gpd
import rasterio
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.warp import reproject, transform_bounds
from rasterio.transform import from_origin

RAW_VEC = Path("data/raw/vectors")
RAW_RAS = Path("data/raw/rasters")
PROC_RAS = Path("data/processed_rasters")
PROC_RAS.mkdir(parents=True, exist_ok=True)
GEODB_PATH = Path("data/china_spatiotemporal.gpkg")

CHINA_ALBERS_PROJ4 = (
    "+proj=aea +lat_1=25 +lat_2=47 +lat_0=0 +lon_0=105 "
    "+x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
)
CHINA_ALBERS = CRS.from_proj4(CHINA_ALBERS_PROJ4)

NODATA = 255

# Resolucao-alvo (m) por tema. Todos os tiles de um tema saem na MESMA grade,
# ancorada na origem do CRS, para que o VRT do 03b alinhe corretamente.
RESOLUCAO_TEMA = {
    "modis_lulc_timeseries_500m": 500,
    "esa_worldcover_30m": 30,
    "hansen_gfc_30m": 30,
    "openlandmap_soc_250m": 250,
}

PERFIL_SAIDA = {
    "driver": "GTiff",
    "compress": "lzw",
    "tiled": True,
    "blockxsize": 512,
    "blockysize": 512,
    "BIGTIFF": "IF_SAFER",
    "nodata": NODATA,
}
NIVEIS_OVERVIEW = [2, 4, 8, 16, 32, 64]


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


def identificar_tema(nome: str) -> str | None:
    for tema in RESOLUCAO_TEMA:
        if nome.lower().startswith(tema):
            return tema
    return None


def grade_alinhada(bounds, res: float):
    """Expande os limites para multiplos exatos da resolucao (equivalente ao -tap do gdalwarp)."""
    left, bottom, right, top = bounds
    left = math.floor(left / res) * res
    bottom = math.floor(bottom / res) * res
    right = math.ceil(right / res) * res
    top = math.ceil(top / res) * res
    width = int(round((right - left) / res))
    height = int(round((top - bottom) / res))
    return from_origin(left, top, res, res), width, height


def ja_esta_na_grade(src, res: float) -> bool:
    t = src.transform
    return (
        src.crs is not None
        and CRS.from_user_input(src.crs) == CHINA_ALBERS
        and math.isclose(t.a, res, rel_tol=1e-6)
        and math.isclose(abs(t.e), res, rel_tol=1e-6)
        and math.isclose(t.c / res, round(t.c / res), abs_tol=1e-3)
        and math.isclose(t.f / res, round(t.f / res), abs_tol=1e-3)
    )


def processar_raster(tif_path: Path, res: float, out_path: Path):
    with rasterio.open(tif_path) as src:
        # GEE as vezes nao grava a tag de NoData; as exportacoes do 02 usam 255
        src_nodata = src.nodata if src.nodata is not None else NODATA
        perfil = src.profile.copy()
        perfil.update(PERFIL_SAIDA)

        if ja_esta_na_grade(src, res):
            # Caso esperado com o novo 02_export_rasters.py: so regrava com
            # compressao, NoData e overviews (sem reamostragem).
            print("  CRS e grade ja corretos -> sem reprojecao")
            with rasterio.open(out_path, "w", **perfil) as dst:
                for _, janela in src.block_windows(1):
                    dst.write(src.read(window=janela), window=janela)
        else:
            print("  Reprojetando para China Albers em grade alinhada")
            bounds_dst = transform_bounds(src.crs, CHINA_ALBERS, *src.bounds, densify_pts=21)
            transform, width, height = grade_alinhada(bounds_dst, res)
            perfil.update(crs=CHINA_ALBERS, transform=transform, width=width, height=height)
            with rasterio.open(out_path, "w", **perfil) as dst:
                for i in range(1, src.count + 1):
                    reproject(
                        source=rasterio.band(src, i),
                        destination=rasterio.band(dst, i),
                        src_nodata=src_nodata,
                        dst_nodata=NODATA,
                        dst_transform=transform,
                        dst_crs=CHINA_ALBERS,
                        resampling=Resampling.nearest,  # dados categoricos / inteiros
                    )

    # Overviews (piramides) deixam a visualizacao no QGIS/ArcGIS fluida
    with rasterio.open(out_path, "r+") as dst:
        dst.build_overviews(NIVEIS_OVERVIEW, Resampling.nearest)
        dst.update_tags(ns="rio_overview", resampling="nearest")


def verificar_conteudo(out_path: Path) -> bool:
    """Le uma versao reduzida do raster e avisa se nao houver pixels validos."""
    with rasterio.open(out_path) as dst:
        h = max(1, dst.height // 64)
        w = max(1, dst.width // 64)
        amostra = dst.read(1, out_shape=(h, w), masked=True)
        validos = int(amostra.count())
    if validos == 0:
        print(f"  [AVISO] {out_path.name} nao tem pixels validos na amostra (tile vazio?)")
    return validos > 0


def reproject_rasters_albers():
    rasters = sorted(RAW_RAS.glob("*.tif"))
    if not rasters:
        print("[AVISO] Nenhum arquivo .tif encontrado em data/raw/rasters/.")
        return

    vazios = 0
    for tif_path in rasters:
        tema = identificar_tema(tif_path.name)
        if tema is None:
            print(f"[PULADO] Tema nao reconhecido: {tif_path.name}")
            continue

        out_path = PROC_RAS / f"{tif_path.stem.lower()}_albers.tif"
        if out_path.exists() and out_path.stat().st_mtime >= tif_path.stat().st_mtime:
            print(f"[PULADO] Ja processado (mais recente que o original): {out_path.name}")
            continue
        print(f"Processando raster -> {out_path.name} ({RESOLUCAO_TEMA[tema]} m)")
        processar_raster(tif_path, RESOLUCAO_TEMA[tema], out_path)
        if not verificar_conteudo(out_path):
            vazios += 1
        print(f"  [OK] Raster salvo em: {out_path}")

    if vazios:
        print(f"\n[AVISO] {vazios} raster(s) sem pixels validos. Confira a AOI do 02_export_rasters.py.")


if __name__ == "__main__":
    print(f"=== Construindo Geodatabase Espaco-Temporal: {GEODB_PATH} ===")
    ingest_vectors_to_geodb()
    reproject_rasters_albers()
    print("\nConcluido! Vetores em 'data/china_spatiotemporal.gpkg' e rasters em 'data/processed_rasters/'.")

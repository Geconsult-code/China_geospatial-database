import os
from pathlib import Path
import ee
from dotenv import load_dotenv

load_dotenv()
PROJECT_ID = os.getenv("GCP_PROJECT_ID", "mbmeira71")
PROVINCE = os.getenv("TARGET_PROVINCE", "Yunnan Sheng")
ee.Initialize(project=PROJECT_ID)

RASTER_DIR = Path("data/raw/rasters")
RASTER_DIR.mkdir(parents=True, exist_ok=True)


def get_lulc_stack(aoi, anos: list[int]):
    """Carrega a serie temporal de uso do solo (30m) com fallback automatico de asset."""
    # Tenta primeiro o caminho atualizado do CLCD no catalogo comunitario GEE
    try:
        clcd_col = ee.ImageCollection("projects/sat-io/open-datasets/landcover/CLCD")
        clcd_col.first().getInfo()
        bandas = [
            clcd_col.filter(ee.Filter.calendarRange(ano, ano, "year"))
            .first()
            .rename(f"CLCD_{ano}")
            .toUint8()
            for ano in anos
        ]
        print("[INFO] Usando dataset CLCD (30m - Wuhan University)")
        return ee.Image.cat(bandas).clip(aoi), "clcd_timeseries_30m"
    except Exception:
        pass

    # Fallback: GLC_FCS30D (30m - Academia Chinesa de Ciencias, 1985-2022, 35 classes)
    print("[INFO] Usando dataset GLC_FCS30D (30m - Chinese Academy of Sciences)")
    glc_col = ee.ImageCollection(
        "projects/sat-io/open-datasets/GLC-FCS30D/dense-time-series-classification"
    )
    glc_mosaic = glc_col.mosaic().clip(aoi)
    # No GLC_FCS30D, as bandas sao nomeadas b1..b26 correspondendo aos anos da serie
    # Mapeamento dos anos disponiveis: 1985, 1990, 1995, 2000..2022
    anos_disponiveis = [1985, 1990, 1995] + list(range(2000, 2023))
    bandas_sel = []
    nomes_novos = []
    for ano in anos:
        ano_ref = min(anos_disponiveis, key=lambda x: abs(x - ano))
        idx = anos_disponiveis.index(ano_ref) + 1
        bandas_sel.append(f"b{idx}")
        nomes_novos.append(f"GLC_{ano_ref}")

    return glc_mosaic.select(bandas_sel).rename(nomes_novos).toUint8(), "glc_fcs30d_timeseries_30m"


def exportar_rasters_provincia(
    nome_provincia_gaul: str = PROVINCE,
    anos_lulc: list[int] = [2000, 2005, 2010, 2015, 2020, 2022],
):
    aoi = (
        ee.FeatureCollection("FAO/GAUL/2025/level1")
        .filter(ee.Filter.eq("ADM0_NAME", "China"))
        .filter(ee.Filter.eq("ADM1_NAME", nome_provincia_gaul))
    )
    region = aoi.geometry().bounds()

    # 1. Serie Temporal de Uso do Solo (30m)
    lulc_stack, prefix_lulc = get_lulc_stack(aoi, anos_lulc)
    ee.batch.Export.image.toDrive(
        image=lulc_stack,
        description=f"LULC_Stack_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports",
        fileNamePrefix=prefix_lulc,
        region=region,
        scale=30,
        crs="EPSG:4326",
        maxPixels=1e13,
        fileFormat="GeoTIFF",
    ).start()
    print(f"[GEE Task Iniciada] Uso do Solo Multibanda ({anos_lulc})")

    # 2. Hansen Global Forest Change (30m)
    hansen = ee.Image("UMD/hansen/global_forest_change_2023_v1_11").clip(aoi)
    ee.batch.Export.image.toDrive(
        image=hansen.select(["treecover2000", "lossyear"]).toUint8(),
        description=f"Hansen_GFC_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports",
        fileNamePrefix="hansen_gfc_30m",
        region=region,
        scale=30,
        crs="EPSG:4326",
        maxPixels=1e13,
        fileFormat="GeoTIFF",
    ).start()
    print("[GEE Task Iniciada] Hansen Treecover2000 & LossYear")

    # 3. SoilGrids 2.0 Carbono Organico (250m)
    soc = (
        ee.Image("projects/soilgrids-isric/soc_mean")
        .select(["soc_0-5cm_mean", "soc_5-15cm_mean", "soc_15-30cm_mean"])
        .clip(aoi)
    )
    ee.batch.Export.image.toDrive(
        image=soc,
        description=f"SoilGrids_SOC_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports",
        fileNamePrefix="soilgrids_soc_250m",
        region=region,
        scale=250,
        crs="EPSG:4326",
        maxPixels=1e13,
        fileFormat="GeoTIFF",
    ).start()
    print("[GEE Task Iniciada] SoilGrids Carbono Organico")
    print("\nAcompanhe as tarefas em: https://code.earthengine.google.com/tasks")


if __name__ == "__main__":
    exportar_rasters_provincia()
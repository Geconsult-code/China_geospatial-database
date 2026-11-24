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

def exportar_rasters_provincia(nome_provincia_gaul: str = PROVINCE, anos_clcd: list[int] = [2000, 2005, 2010, 2015, 2020, 2023]):
    aoi = ee.FeatureCollection("FAO/GAUL/2015/level1").filter(ee.Filter.eq("ADM0_NAME", "China")).filter(ee.Filter.eq("ADM1_NAME", nome_provincia_gaul))
    region = aoi.geometry().bounds()

    clcd_col = ee.ImageCollection("projects/sat-io/open-datasets/CLCD")
    bandas_clcd = [clcd_col.filter(ee.Filter.calendarRange(ano, ano, "year")).first().rename(f"CLCD_{ano}").toUint8() for ano in anos_clcd]
    clcd_stack = ee.Image.cat(bandas_clcd).clip(aoi)

    ee.batch.Export.image.toDrive(
        image=clcd_stack, description=f"CLCD_Stack_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports", fileNamePrefix="clcd_timeseries_30m",
        region=region, scale=30, crs="EPSG:4326", maxPixels=1e13, fileFormat="GeoTIFF"
    ).start()
    print(f"[GEE Task Iniciada] CLCD Multibanda ({anos_clcd})")

    hansen = ee.Image("UMD/hansen/global_forest_change_2023_v1_11").clip(aoi)
    ee.batch.Export.image.toDrive(
        image=hansen.select(["treecover2000", "lossyear"]).toUint8(), description=f"Hansen_GFC_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports", fileNamePrefix="hansen_gfc_30m",
        region=region, scale=30, crs="EPSG:4326", maxPixels=1e13, fileFormat="GeoTIFF"
    ).start()
    print("[GEE Task Iniciada] Hansen Treecover2000 & LossYear")

    soc = ee.Image("projects/soilgrids-isric/soc_mean").select(["soc_0-5cm_mean", "soc_5-15cm_mean", "soc_15-30cm_mean"]).clip(aoi)
    ee.batch.Export.image.toDrive(
        image=soc, description=f"SoilGrids_SOC_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports", fileNamePrefix="soilgrids_soc_250m",
        region=region, scale=250, crs="EPSG:4326", maxPixels=1e13, fileFormat="GeoTIFF"
    ).start()
    print("[GEE Task Iniciada] SoilGrids Carbono Organico")

if __name__ == "__main__":
    exportar_rasters_provincia()
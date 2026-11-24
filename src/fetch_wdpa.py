import os
from pathlib import Path
import ee
import geemap
import geopandas as gpd
from dotenv import load_dotenv

load_dotenv()
ee.Initialize(project=os.getenv("GCP_PROJECT_ID", "mbmeira71"))
RAW_DIR = Path("data/raw/vectors")
dest = RAW_DIR / "china_wdpa_polygons.gpkg"

print("Extraindo Areas Protegidas (WDPA) da China via Google Earth Engine...")
wdpa_fc = ee.FeatureCollection("WCMC/WDPA/current/polygons").filter(ee.Filter.eq("ISO3", "CHN"))
tmp = RAW_DIR / "_tmp_wdpa.geojson"
geemap.ee_to_geojson(wdpa_fc, filename=str(tmp))
gdf = gpd.read_file(tmp)
gdf.to_file(dest, driver="GPKG")
tmp.unlink(missing_ok=True)
print(f"[OK] Salvo: {dest} ({len(gdf)} areas protegidas)")
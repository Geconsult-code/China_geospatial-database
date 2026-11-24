import zipfile
from pathlib import Path
import geopandas as gpd
import requests
from tqdm import tqdm

RAW_DIR = Path("data/raw/vectors")
RAW_DIR.mkdir(parents=True, exist_ok=True)

def download_file(url: str, dest_path: Path):
    if dest_path.exists():
        print(f"[OK] Arquivo ja existe: {dest_path.name}")
        return
    resp = requests.get(url, stream=True, timeout=120)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))
    with open(dest_path, "wb") as f, tqdm(desc=dest_path.name, total=total, unit="iB", unit_scale=True) as bar:
        for chunk in resp.iter_content(chunk_size=8192):
            bar.update(f.write(chunk))

def fetch_admin_boundaries():
    for level in ["ADM1", "ADM2"]:
        api_url = f"https://www.geoboundaries.org/api/current/gbOpen/CHN/{level}/"
        meta = requests.get(api_url, timeout=30).json()
        dest = RAW_DIR / f"china_{level.lower()}.geojson"
        print(f"Baixando limites {level} da China...")
        download_file(meta["gjDownloadURL"], dest)

def fetch_resolve_ecoregions():
    dest = RAW_DIR / "china_ecoregions_resolve2017.gpkg"
    if dest.exists():
        print(f"[OK] Ecorregioes ja baixadas: {dest.name}")
        return
    print("Consultando ArcGIS REST Geoservice (RESOLVE Ecoregions 2017)...")
    rest_url = "https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/Resolve_Ecoregions_2017/FeatureServer/0/query"
    params = {
        "where": "1=1",
        "geometry": "73.0,18.0,136.0,54.0",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "ECO_ID,ECO_NAME,BIOME_NUM,BIOME_NAME,REALM,NNH_NAME",
        "outSR": "4326",
        "f": "geojson",
    }
    resp = requests.get(rest_url, params=params, timeout=180)
    resp.raise_for_status()
    gdf_eco = gpd.read_file(resp.text)
    china_adm1 = gpd.read_file(RAW_DIR / "china_adm1.geojson")
    gdf_eco_clipped = gpd.clip(gdf_eco, china_adm1)
    gdf_eco_clipped.to_file(dest, driver="GPKG")
    print(f"[OK] Salvo: {dest} ({len(gdf_eco_clipped)} poligonos)")

def fetch_wdpa_protected_areas():
    wdpa_url = "https://d1gam3xoknrgr2.cloudfront.net/current/WDPA_WDOECM_CHN_shp.zip"
    zip_dest = RAW_DIR / "WDPA_CHN.zip"
    extract_dir = RAW_DIR / "wdpa_chn"
    if not extract_dir.exists():
        print("Baixando areas protegidas WDPA (Protected Planet)...")
        try:
            download_file(wdpa_url, zip_dest)
            with zipfile.ZipFile(zip_dest, "r") as zf:
                zf.extractall(extract_dir)
            print(f"[OK] WDPA extraido em {extract_dir}")
        except Exception as e:
            print(f"[AVISO] Falha no download direto ({e}). Baixe manualmente em protectedplanet.net e extraia em data/raw/vectors/wdpa_chn/")

if __name__ == "__main__":
    fetch_admin_boundaries()
    fetch_resolve_ecoregions()
    fetch_wdpa_protected_areas()
# China Geospatial Database (China_geospatial-database)

Pipeline automatizado em Python para aquisicao, padronizacao espacial, mosaicagem virtual e estilizacao cartografica de bases geograficas publicas sobre o territorio chines, estruturado para analises espaco-temporais de uso do solo, dinamica florestal, biodiversidade e carbono organico do solo.

---

## 1. Arquitetura do Repositorio

`	ext
China_geospatial-database/
├── src/
│   ├── 01_fetch_vectors.py       # Limites administrativos (geoBoundaries) e ecorregioes (RESOLVE 2017 via GEE)
│   ├── fetch_wdpa.py             # Areas protegidas da China (UNEP-WCMC WDPA via GEE)
│   ├── 02_export_rasters.py      # Exportacao matricial em lote via Google Earth Engine
│   ├── 03_build_geodb.py         # Reparo topologico, reprojecao metrica e consolidacao (.gpkg e .tif)
│   ├── 03b_mosaic_rasters.py     # Geracao de mosaicos virtuais (VRT) sem sobrecarga de memoria RAM
│   └── 03c_generate_styles.py    # Geracao automatica de paletas oficiais (.qml para QGIS e .clr para ArcGIS Pro)
├── data/                         # Diretorio local ignorado pelo Git (.gitignore)
│   ├── raw/                      # Dados brutos baixados das APIs e do Google Drive
│   ├── processed_rasters/        # Tiles reprojetados individualmente para China Albers Equal Area
│   ├── final_rasters/            # Mosaicos virtuais (.vrt), GeoTIFFs consolidados e estilos (.qml / .clr)
│   └── china_spatiotemporal.gpkg # Geodatabase vetorial padronizado (OGC GeoPackage)
├── .env.example                 # Modelo de variaveis de ambiente (GCP_PROJECT_ID e TARGET_PROVINCE)
├── .gitignore                    # Bloqueio de dados pesados (>100 MB) e credenciais
└── requirements.txt              # Dependencias Python do pipeline
`

---

## 2. Inventario de Camadas e Fontes de Dados

### 2.1 Camadas Vetoriais (data/china_spatiotemporal.gpkg)
| Camada | Fonte / Catalogo | Descricao | Cobertura |
| :--- | :--- | :--- | :--- |
| dm1_provincias | geoBoundaries (gbOpen/CHN/ADM1) | Limites politicos de 1o nivel (Provincias, Regioes Autonomas e Municipios diretos) | Nacional |
| dm2_prefeituras | geoBoundaries (gbOpen/CHN/ADM2) | Limites politicos de 2o nivel (Prefeituras e Cidades-Prefeitura) | Nacional |
| ecorregioes_resolve | RESOLVE Ecoregions 2017 (RESOLVE/ECOREGIONS/2017) | 66 ecorregioes terrestres, biomas e reinos biogeograficos recortados pela fronteira chinesa | Nacional |
| reas_protegidas_wdpa | UNEP-WCMC (WCMC/WDPA/current/polygons) | Poligonos oficiais de Reservas Naturais Nacionais, Parques Nacionais e sitios protegidos | Nacional |

### 2.2 Camadas Matriciais (data/final_rasters/)
| Arquivo Mosaico | Asset Google Earth Engine | Resolucao | Bandas e Variaveis |
| :--- | :--- | :---: | :--- |
| modis_lulc_timeseries_500m_*.vrt | MODIS/061/MCD12Q1 | 500 m | Serie temporal de uso do solo IGBP (17 classes) para 2001, 2005, 2010, 2015, 2020 e 2023 |
| esa_worldcover_30m_*.vrt | ESA/WorldCover/v200 | 30 m *(nativo 10 m)* | Mapa base de cobertura da terra (11 classes) |
| hansen_gfc_30m_*.vrt | UMD/hansen/global_forest_change_2025_v1_13 | 30 m | Banda 1: 	reecover2000 (%); Banda 2: lossyear (perda florestal anual 2001-2025) |
| openlandmap_soc_250m_*.vrt | OpenLandMap/SOL/SOL_ORGANIC-CARBON_USDA-6A1C_M/v02 | 250 m | Carbono organico do solo (escala x2 g/kg) nas profundidades de 0 cm, 10 cm e 30 cm |

---

## 3. Guia Passo a Passo para Reproduzir o Pipeline

### Pre-requisitos
* **Python 3.10+** (recomendado via Miniconda/Anaconda).
* **Conta no Google Earth Engine** vinculada a um projeto ativo no **Google Cloud Platform (GCP)**.
* **QGIS 3.28+** ou **ArcGIS Pro** para visualizacao e analise espacial.

### Etapa 1: Instalar Dependencias e Autenticar
`ash
git clone [https://github.com/Geconsult-code/China_geospatial-database.git](https://github.com/Geconsult-code/China_geospatial-database.git)
cd China_geospatial-database
pip install -r requirements.txt
earthengine authenticate
`

### Etapa 2: Registrar Projeto GCP e Configurar .env
1. Registre seu projeto GCP para uso do Earth Engine em https://console.cloud.google.com/earth-engine/configuration?project=<SEU-PROJECT-ID>.
2. Copie .env.example para .env na raiz do projeto e preencha:
   `env
   GCP_PROJECT_ID=seu-project-id-gcp
   TARGET_PROVINCE=Yunnan Sheng
   `

### Etapa 3: Executar Aquisicao Vetorial e Exportacao Matricial
`ash
python src/01_fetch_vectors.py
python src/fetch_wdpa.py
python src/02_export_rasters.py            # todos os temas
# python src/02_export_rasters.py --temas hansen   # apenas temas especificos (modis esa hansen soc)
`
1. Acompanhe o processamento em https://code.earthengine.google.com/tasks ate que todas as tarefas exibam **Completed**.
2. Baixe todos os arquivos .tif da pasta **China_Geodatabase_Exports** no Google Drive para **data/raw/rasters/**.

### Etapa 4: Padronizacao Espacial, Mosaicagem Virtual e Estilos
`ash
python src/03_build_geodb.py
python src/03b_mosaic_rasters.py
python src/03c_generate_styles.py
`

---

## 4. Padronizacao Cartografica e Uso nos Softwares GIS

* **Sistema de Referencia Espacial (CRS):** Todas as camadas sao padronizadas na projecao metrica equivalente **China Albers Equal Area Conic** (+proj=aea +lat_1=25 +lat_2=47 +lat_0=0 +lon_0=105 +datum=WGS84 +units=m +no_defs).
* **Visualizacao no QGIS:** Arraste data/china_spatiotemporal.gpkg e os mosaicos .vrt de data/final_rasters/ para o mapa. Os estilos .qml sao aplicados automaticamente.
* **Visualizacao no ArcGIS Pro:** Adicione os arquivos .vrt e utilize a ferramenta **Add Colormap** (*Data Management Tools > Raster > Raster Properties*) apontando para os arquivos .clr correspondentes em data/final_rasters/.

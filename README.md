# China Geospatial Database (China_geospatial-database)

Pipeline automatizado em Python para aquisicao, padronizacao espacial, mosaicagem virtual e estilizacao cartografica de bases geograficas publicas sobre o territorio chines, estruturado para analises espaco-temporais de uso do solo, dinamica florestal, biodiversidade e carbono organico do solo.

A versao atual processa uma provincia por vez (padrao: **Yunnan**), definida em `TARGET_PROVINCE` no arquivo `.env`.

---

## 1. Arquitetura do Repositorio

```text
China_geospatial-database/
├── src/
│   ├── 01_fetch_vectors.py       # Limites administrativos (geoBoundaries) e ecorregioes (RESOLVE 2017 via GEE)
│   ├── fetch_wdpa.py             # Areas protegidas da China (UNEP-WCMC WDPA via GEE)
│   ├── 02_export_rasters.py      # Exportacao matricial via Google Earth Engine, ja em China Albers
│   ├── 03_build_geodb.py         # Vetores no GeoPackage + padronizacao dos rasters (NoData, compressao, overviews)
│   ├── 03b_mosaic_rasters.py     # Geracao de mosaicos virtuais (VRT) sem sobrecarga de memoria RAM
│   └── 03c_generate_styles.py    # Paletas oficiais (.qml para QGIS e .clr para ArcGIS Pro)
├── data/                         # Diretorio local ignorado pelo Git (.gitignore)
│   ├── raw/                      # Dados brutos baixados das APIs e do Google Drive
│   ├── processed_rasters/        # GeoTIFFs padronizados (China Albers, NoData = 255, overviews)
│   ├── final_rasters/            # Mosaicos virtuais (.vrt) e estilos (.qml / .clr)
│   ├── china_spatiotemporal.gpkg # Geodatabase vetorial padronizado (OGC GeoPackage)
│   └── China_database.qgz        # Projeto QGIS com camadas e estilos
├── .env.example                  # Modelo de variaveis de ambiente (GCP_PROJECT_ID e TARGET_PROVINCE)
├── .gitignore                    # Bloqueio de dados pesados e credenciais
└── requirements.txt              # Dependencias Python do pipeline
```

---

## 2. Inventario de Camadas e Fontes de Dados

### 2.1 Camadas Vetoriais (`data/china_spatiotemporal.gpkg`)
| Camada | Fonte / Catalogo | Descricao | Cobertura |
| :--- | :--- | :--- | :--- |
| `adm1_provincias` | geoBoundaries (gbOpen/CHN/ADM1) | Limites politicos de 1o nivel (Provincias, Regioes Autonomas e Municipios diretos) | Nacional |
| `adm2_prefeituras` | geoBoundaries (gbOpen/CHN/ADM2) | Limites politicos de 2o nivel (Prefeituras e Cidades-Prefeitura) | Nacional |
| `ecorregioes_resolve` | RESOLVE Ecoregions 2017 (`RESOLVE/ECOREGIONS/2017`) | 66 ecorregioes terrestres, biomas e reinos biogeograficos recortados pela fronteira chinesa | Nacional |
| `areas_protegidas_wdpa` | UNEP-WCMC (`WCMC/WDPA/current/polygons`) | Poligonos oficiais de Reservas Naturais Nacionais, Parques Nacionais e sitios protegidos | Nacional |

### 2.2 Camadas Matriciais (`data/final_rasters/`)
| Arquivo Mosaico | Asset Google Earth Engine | Resolucao | Bandas e Variaveis |
| :--- | :--- | :---: | :--- |
| `modis_lulc_timeseries_500m_*.vrt` | `MODIS/061/MCD12Q1` | 500 m | 6 bandas: uso do solo IGBP (classes 1-17) em 2001, 2005, 2010, 2015, 2020 e 2023 |
| `esa_worldcover_30m_*.vrt` | `ESA/WorldCover/v200` | 30 m *(nativo 10 m, agregado pela moda)* | Cobertura da terra 2021 (11 classes, 10-100) |
| `hansen_gfc_30m_*.vrt` | `UMD/hansen/global_forest_change_2025_v1_13` | 30 m | Banda 1: `treecover2000` (%); Banda 2: `lossyear` (0 = sem perda; 1-25 = perda em 2001-2025) |
| `openlandmap_soc_250m_*.vrt` | `OpenLandMap/SOL/SOL_ORGANIC-CARBON_USDA-6A1C_M/v02` | 250 m | Carbono organico do solo (escala x2 g/kg) nas profundidades de 0 cm, 10 cm e 30 cm |

### 2.3 Convencoes dos rasters
* **Tipo:** `uint8` em todos os temas.
* **NoData = 255:** pixels fora da provincia (inclusive os cantos do retangulo envolvente). O valor 0 e sempre um dado valido (ex.: Hansen `lossyear = 0` -> sem perda).
* **Grade alinhada:** pixels ancorados na origem do CRS (equivalente ao `-tap` do `gdalwarp`), garantindo sobreposicao exata entre tiles e entre temas de mesma resolucao.
* **Overviews:** piramides internas (2-64) para navegacao fluida no QGIS/ArcGIS.

---

## 3. Guia Passo a Passo para Reproduzir o Pipeline

### Pre-requisitos
* **Python 3.10+** (recomendado via Miniconda/Anaconda).
* **Conta no Google Earth Engine** vinculada a um projeto ativo no **Google Cloud Platform (GCP)**.
* **QGIS 3.28+** ou **ArcGIS Pro** para visualizacao e analise espacial.

### Etapa 1: Instalar Dependencias e Autenticar
```bash
git clone https://github.com/Geconsult-code/China_geospatial-database.git
cd China_geospatial-database
pip install -r requirements.txt
earthengine authenticate --auth_mode=notebook
```
No navegador, confirme a conta e o Cloud Project, **deixe desmarcado "Use read-only scopes"** (as exportacoes para o Drive precisam de escrita), clique em *Generate Token* e cole o codigo no terminal. O token expira em 7 dias; depois disso, repita o comando com `--force`.

> Se `earthengine authenticate` sem parametros mostrar "Este app esta bloqueado", use o modo `notebook` acima ou `--auth_mode=gcloud` (requer o Google Cloud SDK).

### Etapa 2: Registrar Projeto GCP e Configurar .env
1. Registre seu projeto GCP para uso do Earth Engine em https://console.cloud.google.com/earth-engine/configuration?project=<SEU-PROJECT-ID>.
2. Copie `.env.example` para `.env` na raiz do projeto e preencha:
   ```env
   GCP_PROJECT_ID=seu-project-id-gcp
   TARGET_PROVINCE=Yunnan
   ```
   A provincia e buscada no **FAO GAUL 2025** (`FAO/GAUL/2025/level1`, campos `ISO3_CODE` e `GAUL1_NAME`). Nomes no padrao antigo (ex.: `Yunnan Sheng`) tambem funcionam: o sufixo administrativo e removido automaticamente. Se a provincia nao for encontrada, o script para e lista os nomes disponiveis.

### Etapa 3: Executar Aquisicao Vetorial e Exportacao Matricial
```bash
python src/01_fetch_vectors.py
python src/fetch_wdpa.py
python src/02_export_rasters.py                   # todos os temas
python src/02_export_rasters.py --temas hansen    # apenas temas especificos (modis esa hansen soc)

# AOI formada por distritos/condados (GAUL 2025 level2) de uma provincia, com identificador proprio:
python src/02_export_rasters.py --provincia Gansu --distritos Ganzhou Linze Gaotai --tag zhangye_cdm
```
Os arquivos levam o identificador da AOI no nome (ex.: `esa_worldcover_30m_zhangye_cdm.tif`), e o `03b_mosaic_rasters.py` gera um mosaico por AOI (`<tema>_<aoi>_albers.vrt`). Arquivos antigos sem identificador sao tratados como `yunnan`. Varias AOIs podem conviver nas mesmas pastas.
1. Confira na saida a linha `[AOI]` (deve listar uma unica feicao, ex.: `['Yunnan Province']`).
2. Acompanhe o processamento em https://code.earthengine.google.com/tasks ate que todas as tarefas exibam **Completed**.
3. Baixe todos os arquivos `.tif` da pasta **China_Geodatabase_Exports** no Google Drive para `data/raw/rasters/`.

> Ao reexportar, apague antes os arquivos antigos da pasta do Drive e de `data/raw/rasters/`, `data/processed_rasters/` e os `.vrt` de `data/final_rasters/`: os nomes se repetem e versoes antigas se misturariam ao mosaico.

### Etapa 4: Padronizacao Espacial, Mosaicagem Virtual e Estilos
```bash
python src/03_build_geodb.py
python src/03b_mosaic_rasters.py
python src/03c_generate_styles.py
```
O `03_build_geodb.py` regrava os rasters ja em China Albers sem reamostragem (apenas NoData, compressao LZW e overviews). Rasters recebidos em outro CRS sao reprojetados (vizinho mais proximo) para a resolucao fixa do tema em grade alinhada. Ao final, o script avisa se algum raster ficou sem pixels validos.

---

## 4. Padronizacao Cartografica e Uso nos Softwares GIS

* **Sistema de Referencia Espacial (CRS):** todas as camadas usam a projecao equivalente **China Albers Equal Area Conic** (`+proj=aea +lat_1=25 +lat_2=47 +lat_0=0 +lon_0=105 +datum=WGS84 +units=m +no_defs`). Os rasters ja sao exportados do GEE nesse CRS.
* **Visualizacao no QGIS:** abra `data/China_database.qgz` (camadas e estilos ja configurados) ou arraste `data/china_spatiotemporal.gpkg` e os mosaicos `.vrt` de `data/final_rasters/` para o mapa; os estilos `.qml` de mesmo nome sao aplicados automaticamente. Os estilos de MODIS e SOC exibem a banda 1 (2001 / 0 cm); troque a banda em *Propriedades > Simbologia*.
* **Visualizacao no ArcGIS Pro:** adicione os arquivos `.vrt` e utilize a ferramenta **Add Colormap** (*Data Management Tools > Raster > Raster Properties*) apontando para os arquivos `.clr` correspondentes em `data/final_rasters/`.
* **Caminhos absolutos:** os `.vrt` referenciam os GeoTIFFs de `data/processed_rasters/` por caminho absoluto. Ao mover ou clonar o repositorio em outra maquina, rode novamente `03b_mosaic_rasters.py`.

---

## 5. Historico de Alteracoes

### v0.3.0
* **Correcao critica:** o filtro da provincia usava os campos do GAUL 2015 (`ADM0_NAME`/`ADM1_NAME`) no GAUL 2025, resultando em AOI vazia e exportacao global sem dados (todos os pixels = 0). Agora usa `ISO3_CODE`/`GAUL1_NAME` e aborta se a selecao vier vazia.
* Exportacao direta em China Albers com grade alinhada (antes: EPSG:4326 + reprojecao tile a tile, com resolucoes diferentes entre tiles e mosaico desalinhado).
* NoData = 255 em todos os temas; `unmask(..., sameFootprint=False)` para preencher toda a area fora da provincia; Hansen `lossyear` sem perda volta a ser 0.
* Hansen atualizado para `global_forest_change_2025_v1_13` (perda ate 2025); estilos ajustados para 2001-2025.
* ESA WorldCover agregado de 10 m para 30 m pela moda.
* Opcao `--temas` em `02_export_rasters.py`; overviews e verificacao de conteudo em `03_build_geodb.py`.

### v0.4.0
* Multiplas AOIs: opcoes `--provincia`, `--distritos` (GAUL 2025 level2) e `--tag` no `02_export_rasters.py`; identificador da AOI nos nomes dos arquivos; um mosaico e um estilo `.qml` por AOI no `03b`/`03c`.
* `03_build_geodb.py` pula rasters ja processados.
* Primeira AOI adicional: `zhangye_cdm` (Ganzhou, Linze e Gaotai, Zhangye, Gansu - projetos CDM 5119 e 5106).

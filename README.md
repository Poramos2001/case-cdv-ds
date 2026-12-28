# case-cdv-ds

Minha resolução do case de data science da Casa dos Ventos.

## Como executar

Requer Python 3.12+ e acesso à internet (os dados são baixados do bucket público da ONS, sem credenciais AWS).

```bash
# Com uv (recomendado, usa o uv.lock)
uv sync

# Ou com pip
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Depois abra o `main.ipynb` (VS Code ou `jupyter lab`), selecione o kernel do `.venv` e rode as células em ordem, **a partir da raiz do repositório**: os caminhos (`data/`, `etl/spes_casa_dos_ventos.csv`) são relativos a ela.

A primeira execução baixa os arquivos para `data/raw/`. As seguintes só baixam o que mudou no bucket. O ETL roda na célula `etl.run()`, que por padrão pega os últimos 6 meses. Para outro período, use `etl.run("2025-01", "2025-06")`. Os dados tratados ficam em `data/processed/` e os relatórios de qualidade em `data/dq_reports/`.

O ETL também roda fora do notebook: `python -c "import etl; etl.run()"`.

## Decisões de projeto do ETL (`etl/`)

(Demais decisões encontram-se diretamente no notebook `main.ipynb`)

### Extract (`extract.py`)

**Ferramentas**
- `boto3` com acesso anônimo (`UNSIGNED`) direto ao S3: dá acesso aos metadados do objeto (`HEAD`), o que permite extração incremental inteligente. `polars`, `duckdb`, `fsspec` ou `httpx` puro seriam overkill ou não dariam os metadados.
- `pyarrow` para ler Parquet e validar o arquivo baixado. O retorno é um DataFrame pandas (ou `pa.Table` com `as_table=True`).

**Cache incremental**
- Os arquivos ficam em `data/raw/<bucket>/<key>`, com um manifesto `.ons_manifest.json` guardando `etag`, `last_modified`, `size` e `version_id` de cada objeto.
- O bucket não tem versioning (verificado), então a checagem de mudança usa ETag, last modified e tamanho. O arquivo só é baixado de novo se algum desses mudou ou se a cópia local sumiu ou tem tamanho diferente.

**Download atômico e consistente**
- O download vai para um arquivo temporário (`.part`) na mesma pasta, e só é renomeado (`os.replace`) depois de validado. Um download interrompido nunca deixa um arquivo parcial no lugar do bom.
- `GET` único e condicional (`IfMatch` com o ETag): se o objeto for trocado entre o `HEAD` e o `GET`, a requisição é rejeitada. O `GET` único também evita que um multipart misture versões diferentes.
- O `HEAD` é refeito antes e depois do download. Se os metadados ou o tamanho divergirem, tenta de novo, até `max_attempts` (3) vezes. Depois disso, levanta `RuntimeError`.
- O Parquet é validado (`pq.read_metadata`) antes de substituir a cópia em cache.
- O manifesto só é atualizado depois da instalação do arquivo. Se o processo cair no meio, o pior caso é um novo download.
- `_safe_key` rejeita chaves S3 com `..`, `/` inicial, `\` etc., para que uma chave maliciosa não escreva fora de `data/raw`.

**Premissas de concorrência e falhas**
- A extração não é paralelizada. Paralelizar exigiria um lock no manifesto.
- Assumo que a máquina não vai crashar durante a escrita do manifesto (a escrita em si não é atômica, ver limitações).

**Meses ausentes**
- Arquivo inexistente (`404`, `NoSuchKey`, `NotFound`) vira um warning e o mês é pulado, porque o mês corrente ou o mais recente pode ainda não estar publicado. Outros erros do S3 são propagados.
- Se nenhum arquivo for encontrado para um dos tipos (regular ou detalhado), levanta `FileNotFoundError`.

### Transform (`transform.py`)

Havia poucos nulos e duplicatas, então não faz sentido um tratamento pesado (imputar média/mediana, descartar dias inteiros por excesso de nulos etc.). A regra é simples: **descartar a linha problemática e reportar**.

**Dados detalhados (por SPE)** — uma linha é descartada se:
- é duplicada (a primeira ocorrência é mantida);
- `val_ventoverificado` é nulo;
- `val_geracaoverificada` é nulo;
- `flg_dadoventoinvalido` é nulo ou diferente de 0 (vento marcado como inválido).

Esses campos são os que influenciam o modelo. Os nulos nas demais colunas não são tratados. Uma linha que quebra várias regras é descartada uma vez, com todos os motivos listados.

**Dados do complexo** — só têm as duplicatas removidas. Não há valores verificados a validar nesse nível.

**Filtro da Casa dos Ventos**
- Só ficam as SPEs da CDV, e cada linha ganha o `projeto`.
- O vínculo é feito pelo "núcleo" do CEG (`033682-3` em `EOL.CV.MA.033682-3.01`), casado com a coluna `ceg` de `etl/spes_casa_dos_ventos.csv`.
- O filtro vem depois da limpeza, então o relatório de qualidade cobre todas as SPEs da ONS, não só as da CDV.

**Relatório de qualidade de dados**
- Para cada dataset, o log mostra linhas de entrada, mantidas e descartadas, a contagem por motivo, as primeiras `DQ_MAX_ROWS` (20) linhas descartadas e o percentual de nulos por coluna depois da limpeza.
- Se mais linhas que esse limite forem descartadas, o relatório completo também é gravado em `data/dq_reports/dq_report_<nome>_<timestamp>.log`.

### Load (`load.py`)

- Dois Parquets em `data/processed/` (`complex.parquet` e `spe.parquet`), sem índice, sobrescrevendo os da execução anterior. Parquet mantém tipos e é bem mais rápido de reler que CSV.
- `run()` também devolve os dois DataFrames, para uso direto no notebook.

## Limitações conhecidas

- A escrita do manifesto (`open(..., "w")`) não é atômica. Um crash no meio deixa um JSON truncado e o `_load_manifest` seguinte falha com `JSONDecodeError`. Gravar em arquivo temporário e usar `os.replace`, como no download, resolveria.
- A gravação dos Parquets processados também não é atômica.
- O intervalo padrão (últimos 6 meses) depende da data atual (`date.today()`).

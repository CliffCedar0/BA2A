# Battery A2A Framework

Battery A2A Framework 是一套面向电池健康评估与审计的 A2A 工作流，核心由以下部分组成：

- `Triage -> Perception -> Computation -> Audit(Path B)`
- 结构化的 SABER 证据包
- 通过 OpenAI-compatible 接口调用本地 LLM 的完整审计生成
- 面向 `Lu source + vin93 + BatICM` 的跨域实验与治理评估

当前仓库已经按“服务器可直接跑全量正式实验”的方式整理。

## 1. 创建 Conda 环境

```bash
conda create -n battery-a2a python=3.10 -y
conda activate battery-a2a
```

如果你在 macOS 上运行，后续 `xgboost` 导入失败，可以额外安装：

```bash
brew install libomp
```

## 2. 安装依赖

在仓库根目录执行：

```bash
pip install -r requirements.txt
pip install -e .
```

`requirements.txt` 中已经包含当前正式实验所需依赖和测试依赖。

## 3. 配置 Ollama 与 Qwen

审计层通过 OpenAI-compatible 接口调用本地模型，推荐直接使用 Ollama。

### 3.1 启动 Ollama

先从 [Ollama 官网](https://ollama.com/) 安装，然后启动服务：

```bash
ollama serve
```

### 3.2 准备 Qwen 模型

本项目默认模型名为：

```text
qwen3.5:9b
```

如果你的 Ollama 中已经有这个 tag，可以直接使用。  
如果你的本地 Ollama 使用了别的 Qwen tag，请把下面命令里的模型名替换成你实际的 tag。

先查看本地模型：

```bash
ollama list
```

然后设置环境变量：

```bash
export BATTERYCLAW_LLM_BACKEND=openai
export BATTERYCLAW_LLM_MODEL=qwen3.5:9b
export OPENAI_BASE_URL=http://127.0.0.1:11434/v1
export OPENAI_API_KEY=ollama
```

## 4. 下载并准备数据集

本仓库**不直接分发原始电池数据**。你需要先把数据下载并放到本地，再按下面的目录约定组织。

### 4.1 Lu source 数据集

请先解压 Lu 数据集，并确保目录结构如下：

```text
data/
  battery_dataset1.tar/
    battery_dataset1/
      data/
      label/
        label.csv
```

正式实验会用到这两个路径：

- `data/battery_dataset1.tar/battery_dataset1/data`
- `data/battery_dataset1.tar/battery_dataset1/label/label.csv`

### 4.2 Liu `vin93.csv`

把外部目标域 CSV 放到：

```text
data/vin93.csv
```

### 4.3 BatICM 外部目标域

BatICM 作为第二个外部目标域使用。你可以把仓库 clone 下来，然后把解压后的车辆 CSV 放到一个目录中，例如：

```bash
mkdir -p data/baticm
git clone https://github.com/BatICM/battery-charging-data-of-on-road-electric-vehicles.git data/baticm_repo
find data/baticm_repo -maxdepth 3 -name '*.csv' -exec cp {} data/baticm/ \;
```

正式 runner 期望的目录形式是：

```text
data/baticm/
  *.csv
```

### 4.4 Policy corpus

如果你已经有本地 policy corpus，请保持在：

```text
data/policy_corpus/
```

当前仓库默认会使用：

- `data/policy_corpus/index.json`
- `data/policy_corpus/manifest.json`
- `data/policy_corpus/embeddings.npy`

如果你放在别的位置，运行时用 `--policy-corpus-dir` 指定即可。

## 5. 运行全量正式实验

服务器上推荐使用统一入口：

```bash
python scripts/run_unified_experiments.py \
  --lu-data-dir data/battery_dataset1.tar/battery_dataset1/data \
  --lu-label-csv data/battery_dataset1.tar/battery_dataset1/label/label.csv \
  --liu-csv data/vin93.csv \
  --baticm-csv-dir data/baticm \
  --policy-corpus-dir data/policy_corpus \
  --output-dir results/formal_runs/full_run \
  --llm-model qwen3.5:9b \
  --ollama-base-url http://127.0.0.1:11434/v1 \
  --openai-api-key ollama
```

这条命令的默认行为是：

- 如果不传 `--n`，就使用 **全量 Lu source 数据**
- `vin93` 按完整 external target transfer 路径运行
- BatICM 按完整第二 external target 路径运行
- robustness 按正式实验全量运行
- LLM 审计导出默认开启

### 先做 dry-run

建议先打印计划，确认路径和配置正确：

```bash
python scripts/run_unified_experiments.py \
  --lu-data-dir data/battery_dataset1.tar/battery_dataset1/data \
  --lu-label-csv data/battery_dataset1.tar/battery_dataset1/label/label.csv \
  --liu-csv data/vin93.csv \
  --baticm-csv-dir data/baticm \
  --policy-corpus-dir data/policy_corpus \
  --output-dir results/formal_runs/dry_run \
  --llm-model qwen3.5:9b \
  --ollama-base-url http://127.0.0.1:11434/v1 \
  --openai-api-key ollama \
  --print-plan
```

### 调试时只跑部分 source

如果只是调试流程，可以显式加 `--n`：

```bash
python scripts/run_unified_experiments.py \
  --lu-data-dir data/battery_dataset1.tar/battery_dataset1/data \
  --lu-label-csv data/battery_dataset1.tar/battery_dataset1/label/label.csv \
  --liu-csv data/vin93.csv \
  --baticm-csv-dir data/baticm \
  --policy-corpus-dir data/policy_corpus \
  --output-dir results/formal_runs/debug_run \
  --llm-model qwen3.5:9b \
  --ollama-base-url http://127.0.0.1:11434/v1 \
  --openai-api-key ollama \
  --n 100
```

### 调试时跳过 LLM

如果只是验证数值链路或文件组织，可以临时跳过 LLM：

```bash
python scripts/run_unified_experiments.py \
  --lu-data-dir data/battery_dataset1.tar/battery_dataset1/data \
  --lu-label-csv data/battery_dataset1.tar/battery_dataset1/label/label.csv \
  --liu-csv data/vin93.csv \
  --baticm-csv-dir data/baticm \
  --policy-corpus-dir data/policy_corpus \
  --output-dir results/formal_runs/no_llm_debug \
  --skip-llm
```

## 6. 正式实验输出内容

一次 formal run 会在你通过 `--output-dir` 指定的目录下生成完整结果树。

典型结构如下：

```text
results/formal_runs/full_run/
  logs/
  formal_results/
    logs/
    raw/
      source/
      cross_vin93/
      cross_baticm/
      robustness/
      timing/
    report/
    summary/
  current_output/
  run_manifest.json
```

其中包含：

- source 全量 benchmark 结果
- source 全量 Path A / Path B 审计 markdown
- `vin93` 全量 cross-domain transfer 结果
- BatICM 全量 cross-domain transfer 结果
- robustness 全量结果
- 汇总后的表格、markdown 和 `current_output`

## 7. 兼容入口

下面两个入口还保留着，但现在只是转发到统一 runner：

- `test.py`
- `testV2.py`

服务器正式跑实验时，直接用：

```text
scripts/run_unified_experiments.py
```

## 8. 推荐的服务器运行流程

```bash
conda activate battery-a2a
cd /path/to/Battery_A2A_Framework

export BATTERYCLAW_LLM_BACKEND=openai
export BATTERYCLAW_LLM_MODEL=qwen3.5:9b
export OPENAI_BASE_URL=http://127.0.0.1:11434/v1
export OPENAI_API_KEY=ollama

python scripts/run_unified_experiments.py \
  --lu-data-dir data/battery_dataset1.tar/battery_dataset1/data \
  --lu-label-csv data/battery_dataset1.tar/battery_dataset1/label/label.csv \
  --liu-csv data/vin93.csv \
  --baticm-csv-dir data/baticm \
  --policy-corpus-dir data/policy_corpus \
  --output-dir results/formal_runs/full_run \
  --llm-model qwen3.5:9b \
  --ollama-base-url http://127.0.0.1:11434/v1 \
  --openai-api-key ollama
```

如果中途运行中断，直接换一个新的输出目录重新运行即可，不需要清空整个仓库。

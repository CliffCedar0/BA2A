# Datasets Layout

当前仓库已经把正式实验需要的数据统一整理到 `datasets/` 目录下。

目录结构如下：

```text
datasets/
  lu/
    battery_dataset1.tar.gz
  liu/
    vin93.csv
  baticm/
    #1.csv ... #20.csv
  policy_corpus/
    index.json
    manifest.json
    embeddings.npy
    raw/
  archives/
    battery_dataset1.tar.gz
    battery_dataset2.tar.gz
    battery_dataset3.tar.gz
```

说明：

- `lu/`：正式 source 数据压缩包；同步到服务器后先解压 `battery_dataset1.tar.gz`
- `liu/`：`vin93` 外部目标域
- `baticm/`：BatICM 解压后的 20 个车辆 CSV
- `policy_corpus/`：审计检索和政策约束所需本地语料
- `archives/`：原始压缩包备份

兼容性说明：

- 仓库里的 `data/` 目录已经做了兼容软链接，旧脚本若仍引用 `data/...` 也能继续工作
- 正式推荐路径仍然是 `datasets/...`

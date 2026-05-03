# Demontage Tasks SA — 项目架构与技术简介

## 项目概述

本项目是一个**装配到拆卸动作自动映射系统**，面向工业制造场景（电池组装、RC 车辆传动系统等），实现从结构化装配工序描述自动推导对应的拆卸操作指令。系统以 Python 脚本为核心，结合本体论（Ontology）规则库与 GPT-4o 大语言模型，构建了一条「规则映射 → LLM 补全与精炼」的两阶段处理流水线。

---

## 整体架构

```
输入 YAML（装配步骤）
        │
        ▼
┌───────────────────┐
│   mapping.py      │  阶段一：规则映射
│  （同义词匹配）    │  ──▶ LLM 提取 assembly_action（Neue Version）
└────────┬──────────┘
         │  mapped_*.json
         ▼
┌───────────────────┐
│   refine.py       │  阶段二：LLM 精炼
│  （GPT-4o 补全）  │  ──▶ 填充 disassembly_action / description / note
└────────┬──────────┘
         │  refined_*.json
         ▼
     结构化拆卸指令（JSON 输出）
```

---

## 目录结构

```
demontage-tasks-sa/
├── assembly_to_disassembly.json   # 核心本体论：装配→拆卸动作词典
├── battery_assembly.yaml          # 示例输入：电池组装工序
├── mapping.py                     # V1 映射脚本（基于 assembly_action 关键字）
├── refine.py                      # V1 精炼脚本（GPT-4o 补全缺失条目）
├── mapped.json                    # V1 映射输出
├── refined.json                   # V1 精炼输出
│
└── Neue Version/                  # V2（新版本，支持自由文本描述输入）
    ├── run_pipeline.py            # 一键运行完整流水线
    ├── mapping.py                 # V2 映射脚本（LLM 先提取动作，再规则映射）
    ├── refine.py                  # V2 精炼脚本（全量条目 LLM 精炼，含多语言支持）
    ├── assembly_to_disassembly.json  # 本体论（与根目录共用同一结构）
    ├── Bandit_Step_A.yaml         # 示例输入：Bandit RC 车传动（组 A）
    ├── Bandit_Step_B.yaml         # 示例输入：Bandit RC 车后悬挂（组 B）
    ├── mapped_Bandit_Step_A.json  # A 组映射输出
    ├── mapped_Bandit_Step_B.json  # B 组映射输出
    ├── refined_Bandit_Step_A.json # A 组精炼输出
    └── refined_Bandit_Step_B.json # B 组精炼输出
```

---

## 核心组件详解

### 1. 本体论词典 `assembly_to_disassembly.json`

系统的规则核心，定义了从装配动作到拆卸动作的映射关系。每个条目包含：

| 字段 | 含义 |
|------|------|
| `group` | 动作类别（如 `Handhaben`、`Verbinden_Formschluss`、`Sonderfunktionen`） |
| `disassembly` | 对应的标准拆卸动作标识符 |
| `syn` | 该装配动作的同义词列表（用于模糊匹配） |

覆盖的动作类别：

- **Handhaben**（搬运/操作）：greifen、bewegen、positionieren、sichern
- **Verbinden_Formschluss**（形状连接）：stecken、verschrauben、klemmen、verrasten
- **Verbinden_Kraftschluss**（力连接）：vernieten、pressen、verschlauchen
- **Verbinden_Stoffschluss**（材料连接）：kleben、löten、schweißen
- **Kontrollieren**（检测）：prüfen、messen
- **Informationsaustausch**（信息交换）：lesen、anzeigen、speichern、steuern
- **Sonderfunktionen**（特殊功能）：dosieren、beschichten、dichten、füllen、vergießen、aufladen

### 2. `mapping.py` — 阶段一：规则映射

**V1（根目录）**

- 读取含 `assembly_action` 字段的 YAML 文件
- 通过同义词索引对动作文本做**子字符串匹配**，找到对应的规范词条
- 查询本体论，输出对应的拆卸动作标识符
- 无法匹配时标记为 `"--"`

```
battery_assembly.yaml  →  [load_ontology]  →  [match_canon]  →  mapped.json
```

**V2（Neue Version/）**

在 V1 基础上增加了 **LLM 动作提取**前置步骤：

1. 当输入步骤只有 `assembly_description`（自由文本）而无 `assembly_action` 时，调用 GPT-4o 从描述中提取一个简洁的动作短语
2. 提取结果送入同义词匹配流程
3. 输出含 `assembly_description` 的完整结构化 JSON

此设计允许系统处理**非结构化的装配说明文本**（如操作手册），大幅扩展了适用范围。

### 3. `refine.py` — 阶段二：LLM 精炼

**V1（根目录）**

- 读取 `mapped.json`，筛选 `disassembly_action == "--"` 的缺失条目
- 将缺失条目批量送入 GPT-4o（`temperature=0`），补全：
  - `disassembly_action`：对应拆卸动作
  - `note`：技术注解（工具/安全/顺序）
- 将 LLM 输出回填到原数据，写出 `refined.json`

**V2（Neue Version/）**

- 将**全部条目**送给 LLM（而非仅缺失项），保证术语和语风一致
- 新增 `disassembly_description` 字段（1-3 句拆卸操作说明）
- **多语言支持**：系统提示明确要求 LLM 识别 `assembly_description` 的语言，并以相同语言输出所有字段，可处理德语、英语、西班牙语等

### 4. `run_pipeline.py` — 流水线编排（V2）

一键调用 `mapping.py` 和 `refine.py` 的编排脚本：

```bash
python run_pipeline.py Bandit_Step_A.yaml
```

- 自动根据输入文件名推导中间文件路径（`mapped_<stem>.json`、`refined_<stem>.json`）
- 顺序执行两个子进程，任一失败则终止并报错

---

## 数据流与文件格式

### 输入格式（YAML）

**V1 格式**（含 `assembly_action` 关键字）：
```yaml
steps:
  - id: 2
    action: "Montage des Batterieträgers (Schrauben)"
    description: "Träger mit Schrauben gefügt"
```

**V2 格式**（自由描述文本）：
```yaml
steps:
  - id: "A-3"
    assembly_description: "Setzen Sie die vier Planetenwellen in die Bohrungen im Inneren des Hauptdifferentialrades ein."
```

### 中间文件（mapped_*.json）
```json
{
  "id": "A-3",
  "assembly_action": "einsetzen",
  "assembly_description": "Setzen Sie die vier Planetenwellen ...",
  "disassembly_action": "entnehmen"
}
```

### 输出文件（refined_*.json）
```json
{
  "id": "A-3",
  "assembly_action": "einsetzen",
  "assembly_description": "Setzen Sie die vier Planetenwellen ...",
  "disassembly_action": "entnehmen",
  "disassembly_description": "Entfernen Sie die vier Planetenwellen aus den Bohrungen ...",
  "note": "Verwenden Sie bei Bedarf ein geeignetes Werkzeug, um die Wellen zu lösen."
}
```

---

## 版本演进对比

| 特性 | V1（根目录） | V2（Neue Version/） |
|------|-------------|---------------------|
| 输入格式 | 含 `assembly_action` 的 YAML | 含 `assembly_description` 的 YAML |
| 动作提取 | 直接读取字段 | GPT-4o 从描述中提取 |
| 映射方式 | 同义词子字符串匹配 | 同上 |
| LLM 精炼范围 | 仅补全缺失条目 | 全量条目精炼 |
| 输出字段 | `disassembly_action` + `note` | 增加 `disassembly_description` |
| 多语言支持 | 否 | 是（检测输入语言并匹配输出） |
| 流水线编排 | 手动执行 | `run_pipeline.py` 一键运行 |
| 命令行参数 | 硬编码路径 | 动态参数化路径 |

---

## 技术依赖

| 依赖 | 用途 |
|------|------|
| `pyyaml` | 解析装配步骤 YAML 文件 |
| `openai` | 调用 GPT-4o（动作提取 + 精炼） |
| `pathlib` | 文件路径操作 |
| `OPENAI_API_KEY` | 环境变量，需预先设置 |

---

## 快速开始

```bash
# 设置 API Key
export OPENAI_API_KEY="sk-..."

# V1：电池组装示例（两步手动执行）
cd demontage-tasks-sa/
python mapping.py          # 输出 mapped.json
python refine.py           # 输出 refined.json

# V2：一键运行完整流水线
cd "Neue Version/"
python run_pipeline.py Bandit_Step_A.yaml
# 输出：mapped_Bandit_Step_A.json + refined_Bandit_Step_A.json
```

---

## 应用场景

- **循环经济 / 产品再制造**：从装配手册自动生成拆卸指令，辅助工人培训
- **数字孪生**：为产品生命周期管理系统提供结构化的拆卸知识图谱
- **机器人拆卸规划**：将拆卸步骤序列化为可供机器人执行的任务描述
- **知识图谱构建**：批量生成装配-拆卸对，丰富制造领域本体论

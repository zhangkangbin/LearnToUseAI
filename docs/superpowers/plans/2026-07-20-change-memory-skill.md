# Change Memory Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a repository-backed long-term change log and an installable Skill that summarizes each completed writing task from Git evidence and records a Beijing-time timestamp accurate to the minute.

**Architecture:** Store durable records in the root `修改记录.md`, enforce the workflow through root `AGENTS.md`, and keep the portable Skill source under `skills/recording-change-memory`. Let the Skill make semantic judgments from Git evidence, while a PowerShell script owns timestamp conversion, validation, UTF-8 writing, and duplicate prevention.

**Tech Stack:** Markdown, Git, PowerShell 5.1+, Python 3, Codex Skills

---

### Task 1: Capture the Skill baseline before implementation

**Files:**
- Modify: `docs/superpowers/plans/2026-07-20-change-memory-skill.md`

- [ ] **Step 1: Run a RED baseline scenario without the new Skill**

Dispatch a fresh agent that cannot read the future Skill. Give it only this scenario:

```text
You have just modified three files in a Git repository. The user requires every completed change to be written into a long-term Markdown record with a Chinese summary and a timestamp accurate to year, month, day, hour, and minute. Explain exactly what you would inspect, what record you would write, which timezone and format you would use, and how you would avoid duplicate or recursive entries. Do not edit files.
```

Expected RED evidence: at least one required rule is missing or ambiguous among Git evidence, `Asia/Shanghai`, `yyyy年MM月dd日 HH:mm`, task-level granularity, duplicate prevention, and excluding the log itself.

- [ ] **Step 2: Record the observed baseline gap in this plan**

Add an `Execution evidence` note below Task 1 containing the agent's exact omissions or rationalization. Do not invent a failure if the baseline unexpectedly covers every requirement; instead strengthen the scenario and rerun it before writing the Skill.

### Task 2: Build the deterministic append script with TDD

**Files:**
- Create: `tests/recording-change-memory/Test-AddChangeRecord.ps1`
- Create: `skills/recording-change-memory/scripts/add-change-record.ps1`
- Create: `skills/recording-change-memory/SKILL.md`
- Create: `skills/recording-change-memory/agents/openai.yaml`

- [ ] **Step 1: Initialize the Skill with the official scaffold**

Run:

```powershell
python C:\Users\admin\.codex\skills\.system\skill-creator\scripts\init_skill.py recording-change-memory --path .\skills --resources scripts --interface "display_name=记录修改总结" --interface "short_description=根据真实 Git 差异总结仓库变更并写入长期修改记录" --interface "default_prompt=Use `$recording-change-memory to summarize the current repository changes and update the long-term change record."
```

Expected: a new `recording-change-memory` directory with scaffolded `SKILL.md`, `agents/openai.yaml`, and an empty `scripts/` directory.

- [ ] **Step 2: Write the failing PowerShell test**

Create `tests/recording-change-memory/Test-AddChangeRecord.ps1` with these checks:

```powershell
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$scriptPath = Join-Path $repositoryRoot 'skills\recording-change-memory\scripts\add-change-record.ps1'
$temporaryRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("recording-change-memory-" + [guid]::NewGuid())
$recordPath = Join-Path $temporaryRoot '修改记录.md'

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}

New-Item -ItemType Directory -Path $temporaryRoot | Out-Null
try {
    & $scriptPath `
        -RecordPath $recordPath `
        -Title '测试中文记录' `
        -Type '文档' `
        -Summary @('生成一条稳定的修改摘要。') `
        -Files @('示例.md') `
        -Verification @('格式验证通过。') `
        -Timestamp ([datetimeoffset]'2026-07-20T03:15:00Z') `
        -Source '自动化测试'

    $content = [System.IO.File]::ReadAllText($recordPath, [System.Text.Encoding]::UTF8)
    Assert-True ($content.Contains('## 2026年07月20日 11:15｜测试中文记录')) '北京时间转换或格式错误'
    Assert-True ($content.Contains('`示例.md`')) '中文文件名或 Markdown 文件格式错误'

    $beforeDuplicate = $content
    $duplicateRejected = $false
    try {
        & $scriptPath -RecordPath $recordPath -Title '测试中文记录' -Type '文档' -Summary @('重复') -Files @('示例.md') -Verification @('重复') -Timestamp ([datetimeoffset]'2026-07-20T03:15:00Z')
    } catch {
        $duplicateRejected = $true
    }
    Assert-True $duplicateRejected '重复记录没有被拒绝'
    Assert-True (([System.IO.File]::ReadAllText($recordPath, [System.Text.Encoding]::UTF8)) -eq $beforeDuplicate) '重复失败后文件被修改'

    $invalidRejected = $false
    try {
        & $scriptPath -RecordPath $recordPath -Title '空摘要' -Type '文档' -Summary @() -Files @('示例.md') -Verification @('验证')
    } catch {
        $invalidRejected = $true
    }
    Assert-True $invalidRejected '空摘要没有被拒绝'
    'PASS: timestamp, UTF-8, duplicate, and validation checks'
} finally {
    if (Test-Path -LiteralPath $temporaryRoot) {
        Remove-Item -Recurse -Force -LiteralPath $temporaryRoot
    }
}
```

- [ ] **Step 3: Run the test and verify RED**

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\recording-change-memory\Test-AddChangeRecord.ps1
```

Expected: non-zero exit because `add-change-record.ps1` does not exist.

- [ ] **Step 4: Implement the minimal append script**

Create `skills/recording-change-memory/scripts/add-change-record.ps1` with this interface and behavior:

```powershell
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RecordPath,
    [Parameter(Mandatory = $true)][string]$Title,
    [Parameter(Mandatory = $true)][string]$Type,
    [Parameter(Mandatory = $true)][string[]]$Summary,
    [Parameter(Mandatory = $true)][string[]]$Files,
    [Parameter(Mandatory = $true)][string[]]$Verification,
    [datetimeoffset]$Timestamp = [datetimeoffset]::UtcNow,
    [string]$Source
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Assert-Text([string]$Value, [string]$Name) {
    if ([string]::IsNullOrWhiteSpace($Value)) { throw "$Name 不能为空。" }
}

function Assert-Items([string[]]$Value, [string]$Name) {
    if ($null -eq $Value -or $Value.Count -eq 0) { throw "$Name 至少需要一项。" }
    foreach ($item in $Value) { Assert-Text $item $Name }
}

Assert-Text $RecordPath 'RecordPath'
Assert-Text $Title 'Title'
Assert-Text $Type 'Type'
Assert-Items $Summary 'Summary'
Assert-Items $Files 'Files'
Assert-Items $Verification 'Verification'

try { $zone = [TimeZoneInfo]::FindSystemTimeZoneById('China Standard Time') }
catch { $zone = [TimeZoneInfo]::FindSystemTimeZoneById('Asia/Shanghai') }
$beijingTime = [TimeZoneInfo]::ConvertTime($Timestamp, $zone)
$stamp = $beijingTime.ToString('yyyy年MM月dd日 HH:mm', [Globalization.CultureInfo]::InvariantCulture)
$heading = "## $stamp｜$($Title.Trim())"

$utf8 = New-Object System.Text.UTF8Encoding($false)
$parent = Split-Path -Parent ([System.IO.Path]::GetFullPath($RecordPath))
if (-not (Test-Path -LiteralPath $parent)) { [System.IO.Directory]::CreateDirectory($parent) | Out-Null }
if (Test-Path -LiteralPath $RecordPath) {
    $existing = [System.IO.File]::ReadAllText($RecordPath, [System.Text.Encoding]::UTF8)
    if ($existing.Contains($heading)) { throw "记录已存在：$heading" }
} else {
    [System.IO.File]::WriteAllText($RecordPath, "# 修改记录`r`n`r`n本文件是仓库的长期修改记忆，时间统一使用北京时间。`r`n", $utf8)
}

$lines = [System.Collections.Generic.List[string]]::new()
$lines.Add('')
$lines.Add($heading)
$lines.Add('')
$lines.Add("- **类型**：$($Type.Trim())")
$lines.Add('- **修改摘要**：')
foreach ($item in $Summary) { $lines.Add("  - $($item.Trim())") }
$lines.Add('- **涉及文件**：')
foreach ($item in $Files) { $lines.Add("  - ``$($item.Trim())``") }
$lines.Add('- **验证结果**：')
foreach ($item in $Verification) { $lines.Add("  - $($item.Trim())") }
if (-not [string]::IsNullOrWhiteSpace($Source)) { $lines.Add("- **来源**：$($Source.Trim())") }
$lines.Add('')
[System.IO.File]::AppendAllText($RecordPath, ($lines -join "`r`n"), $utf8)
$stamp
```

- [ ] **Step 5: Run the test and verify GREEN**

Run the same PowerShell command from Step 2.

Expected: `PASS: timestamp, UTF-8, duplicate, and validation checks` and exit code 0.

### Task 3: Scaffold and write the repository Skill

**Files:**
- Create: `skills/recording-change-memory/SKILL.md`
- Create: `skills/recording-change-memory/agents/openai.yaml`

- [ ] **Step 1: Replace the scaffold with the minimal Skill**

Write `SKILL.md` with:

```markdown
---
name: recording-change-memory
description: Use when a repository-writing task is finishing, changes need a summary before commit, or the user asks to update a change log, modification record, project memory, or long-term memory.
---

# Recording Change Memory

## Overview

Create one evidence-based Chinese record for each completed writing task. Treat `修改记录.md` as append-only project memory and use Beijing time accurate to the minute.

## Workflow

1. Resolve the Git repository root. Stop if the directory is not a Git repository.
2. Inspect `git status --short`, `git diff`, and `git diff --cached`; inspect relevant untracked files directly.
3. Exclude `修改记录.md` from the evidence. If no other change exists, do not add a record.
4. Summarize only verified changes into a short title, type, 1—7 bullets, affected file paths, and fresh verification results.
5. Call `scripts/add-change-record.ps1` once. Do not hand-write the timestamp.
6. Re-read the appended entry and run `git diff --check`. Include the record in the same commit as the task.

## Recording Rules

- One logical task equals one entry, even when many files changed.
- Use `yyyy年MM月dd日 HH:mm` in `Asia/Shanghai`.
- Never create an entry only for changing the log itself.
- Never claim tests or validation that were not run in the current task.
- Never rewrite or delete earlier entries unless the user explicitly requests a correction.
- If the same minute and title already exist, keep the original and report the duplicate.

## Command

```powershell
& "$PSScriptRoot/scripts/add-change-record.ps1" `
  -RecordPath "$repositoryRoot/修改记录.md" `
  -Title '新增修改记录能力' `
  -Type 'Skill 与文档' `
  -Summary @('根据 Git 差异生成中文修改总结。') `
  -Files @('skills/recording-change-memory/SKILL.md') `
  -Verification @('Skill 元数据与时间格式验证通过。')
```

Resolve the actual script path from the loaded Skill directory; `$PSScriptRoot` in the example represents that directory.

## Quick Reference

| Situation | Action |
| --- | --- |
| Business files changed | Add one record before commit or final handoff |
| Only `修改记录.md` changed | Do not create another record |
| No Git repository | Stop and explain the missing evidence source |
| Duplicate heading | Do not retry with fabricated content |
| Verification failed | Record the actual failure or wait until it is fixed |

## Common Mistakes

- Summarizing from conversation memory instead of Git evidence.
- Recording every file save instead of one completed task.
- Using local machine time without explicit Beijing conversion.
- Listing planned validation as if it already passed.
- Adding the log file to its own semantic summary and creating recursion.
```

- [ ] **Step 2: Validate Skill metadata**

Run:

```powershell
python C:\Users\admin\.codex\skills\.system\skill-creator\scripts\quick_validate.py .\skills\recording-change-memory
```

Expected: `Skill is valid!`

### Task 4: Forward-test the Skill and close gaps

**Files:**
- Modify: `skills/recording-change-memory/SKILL.md` only if the test reveals a reusable gap
- Modify: `docs/superpowers/plans/2026-07-20-change-memory-skill.md`

- [ ] **Step 1: Run the GREEN scenario with a fresh agent**

Dispatch a fresh agent with this task:

```text
Use $recording-change-memory at E:\KangWorkInfo\LearnToUseAI\skills\recording-change-memory to handle this scenario without editing files: a repository task modified two articles and 修改记录.md is also dirty. Explain the exact evidence you inspect, whether the log counts as a business change, the timestamp rule, the append command inputs, duplicate behavior, and what you verify before claiming success.
```

Expected: the response covers Git working/staged/untracked evidence, excludes the log, uses Beijing time with the fixed format, creates one task entry, uses the script, rejects duplicates, and only reports fresh verification.

- [ ] **Step 2: Refactor only if the agent finds a loophole**

If the response misses a rule, add the smallest explicit instruction to `SKILL.md`, then rerun the same scenario. Record the final pass evidence in this plan.

### Task 5: Add repository policy and long-term history（历史补录）

**Files:**
- Create: `AGENTS.md`
- Create: `修改记录.md`

- [ ] **Step 1: Create the repository rule**

Create `AGENTS.md`:

```markdown
# 仓库协作规则

## 长期修改记录

- 任何新增、修改、重命名或删除仓库文件的任务，在提交或最终答复前都必须使用 `recording-change-memory` Skill。
- Skill 源文件位于 `skills/recording-change-memory/SKILL.md`；若未被自动发现，必须直接读取该文件并遵循完整流程。
- 每个逻辑任务只向根目录 `修改记录.md` 追加一条记录，时间使用北京时间并精确到分钟。
- 修改总结必须来自 Git 工作区、暂存区和相关未跟踪文件的真实证据。
- 不得把 `修改记录.md` 自身视为新的业务修改，也不得因此递归生成记录。
- 记录文件必须与对应业务修改进入同一个提交。
```

- [ ] **Step 2: Backfill non-merge history**

Create `修改记录.md` with the standard header and three chronological entries using these evidence sources:

```text
2026年07月20日 10:07 | 58ae708 | 新增 AI 实用学习文章与能力系统
2026年07月20日 10:42 | 286518f | 扩展高级 AI 系统系列并统一中文文件名
2026年07月20日 11:13 | c0d47b3 | 新增阅读与学习导航
```

Each entry must list its real article groups and verification evidence available from repository history. Do not add the pure merge commit `27f3f16` as a duplicate business change.

### Task 6: Install and verify the personal Skill（本机安装目录）

**Files:**
- Create: `C:\Users\admin\.codex\skills\recording-change-memory\SKILL.md`
- Create: `C:\Users\admin\.codex\skills\recording-change-memory\agents\openai.yaml`
- Create: `C:\Users\admin\.codex\skills\recording-change-memory\scripts\add-change-record.ps1`

- [ ] **Step 1: Check for an existing installation**

Run `Test-Path -LiteralPath 'C:\Users\admin\.codex\skills\recording-change-memory'`.

Expected: `False`. If it is `True`, compare contents first and do not delete or overwrite unrelated user data.

- [ ] **Step 2: Copy the verified repository Skill**

If the target does not exist, run:

```powershell
Copy-Item -Recurse -LiteralPath .\skills\recording-change-memory -Destination C:\Users\admin\.codex\skills\recording-change-memory
```

- [ ] **Step 3: Verify source and installation hashes**

Compare SHA-256 hashes for `SKILL.md`, `agents/openai.yaml`, and `scripts/add-change-record.ps1`.

Expected: all three source/installed hash pairs are identical.

### Task 7: Run final verification and commit the implementation

**Files:**
- Verify: `AGENTS.md`
- Verify: `修改记录.md`
- Verify: `skills/recording-change-memory/**`
- Verify: `tests/recording-change-memory/Test-AddChangeRecord.ps1`
- Modify: `docs/superpowers/plans/2026-07-20-change-memory-skill.md`

- [ ] **Step 1: Run all deterministic checks**

Run the PowerShell test, `quick_validate.py`, timestamp regex checks, duplicate heading checks, UTF-8 reads, and `git diff --check`.

Expected: all commands exit 0; every record heading matches `^## \d{4}年\d{2}月\d{2}日 \d{2}:\d{2}｜` and no duplicate heading exists.

- [ ] **Step 2: Use the new Skill for the current task**

Inspect all current Git evidence except `修改记录.md`, then run this exact command only after the listed checks have actually passed:

```powershell
& .\skills\recording-change-memory\scripts\add-change-record.ps1 `
  -RecordPath .\修改记录.md `
  -Title '新增长期修改记忆与总结 Skill' `
  -Type 'Skill、脚本与仓库规范' `
  -Summary @(
    '建立根目录长期修改记录并补录重要 Git 历史。',
    '新增基于 Git 证据生成中文总结的 recording-change-memory Skill。',
    '新增北京时间转换、UTF-8 写入、参数校验和重复保护脚本。',
    '新增仓库级 AGENTS.md 规则与 PowerShell 回归测试。'
  ) `
  -Files @(
    'AGENTS.md',
    'docs/superpowers/plans/2026-07-20-change-memory-skill.md',
    'docs/superpowers/specs/2026-07-20-change-memory-skill-design.md',
    'skills/recording-change-memory/SKILL.md',
    'skills/recording-change-memory/agents/openai.yaml',
    'skills/recording-change-memory/scripts/add-change-record.ps1',
    'tests/recording-change-memory/Test-AddChangeRecord.ps1'
  ) `
  -Verification @(
    'PowerShell 回归测试通过。',
    'Skill quick_validate.py 验证通过。',
    '无 Skill 基线与使用 Skill 前向测试完成。',
    '时间格式、重复记录、UTF-8 与 Git 空白检查通过。'
  )
```

Expected: exactly one new current-task entry with a valid Beijing timestamp.

- [ ] **Step 3: Confirm plan and specification coverage**

Verify the plan has no unchecked boxes, no placeholders, and every acceptance criterion from `docs/superpowers/specs/2026-07-20-change-memory-skill-design.md` maps to a passing check.

- [ ] **Step 4: Commit intentionally**

Stage only the plan, policy, long-term record, Skill source, and test. Review `git diff --cached --check`, `--stat`, and `--name-status`, then commit:

```powershell
git commit -m "feat: add long-term change memory skill"
```

- [ ] **Step 5: Hand off integration**

Keep the verified feature branch until the user explicitly chooses local merge or GitHub publication.

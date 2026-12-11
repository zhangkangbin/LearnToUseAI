# 02｜Structured Outputs 与 JSON Schema

## 1. 为什么不能只要求“返回 JSON”

在提示词里写“返回 JSON”，解析时仍可能遇到代码围栏或多余的说明。API 的 JSON 模式约束 JSON 语法。若下游还需要固定字段、类型和枚举，可在支持的模型上启用严格结构化输出。以 OpenAI Responses API 为例，在 `text.format` 对象里指定 `type: "json_schema"`、名称、Schema 和 `strict: true` 后，完整且未拒答的输出会遵循受支持的 Schema。程序应先检查错误、未完成或拒答，再读取业务对象。[OpenAI 结构化输出与异常处理](https://developers.openai.com/api/docs/guides/structured-outputs)

```mermaid
flowchart LR
    A[自然语言输入] --> B[模型 + JSON Schema]
    B --> C[结构化结果]
    C --> D[业务规则验证]
    D -->|通过| E[保存/展示/调用工具]
    D -->|失败| F[拒绝、修正或人工确认]
```

Schema 只能保证结构，不能保证事实真实。例如 `deadline` 符合日期格式，也可能不是原始材料中的真实日期。

## 2. 周报条目的 Schema

```json
{
  "type": "object",
  "properties": {
    "period": {
      "type": "object",
      "properties": {
        "start": { "type": "string", "format": "date" },
        "end": { "type": "string", "format": "date" }
      },
      "required": ["start", "end"],
      "additionalProperties": false
    },
    "achievements": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "title": { "type": "string", "minLength": 1 },
          "source_id": { "type": "string", "minLength": 1 },
          "status": { "type": "string", "enum": ["confirmed", "needs_confirmation"] }
        },
        "required": ["title", "source_id", "status"],
        "additionalProperties": false
      }
    },
    "open_questions": {
      "type": "array",
      "items": { "type": "string" }
    }
  },
  "required": ["period", "achievements", "open_questions"],
  "additionalProperties": false
}
```

`additionalProperties: false` 拒绝多写的字段，`enum` 把状态限定为约定的值。OpenAI 严格模式要求每层对象都关闭额外字段，并把每个属性列入 `required`。如果新增“负责人”而证据里可能没有姓名，可以让 `owner` 必须出现、类型允许 `["string", "null"]`，缺失时填 `null`。不同模型支持的校验关键字有差异，接入前用选定模型验证示例中的日期格式和最小长度约束。[OpenAI 支持的 JSON Schema 子集](https://developers.openai.com/api/docs/guides/structured-outputs#supported-schemas)

## 3. Schema 设计原则

1. **字段语义单一：** 不用一个 `content` 同时装标题、说明和风险；
2. **区分缺失与空值：** 未知、无内容和不适用不是同一状态；
3. **使用枚举：** 业务状态不要留给自由文本；
4. **限制额外字段：** 防止无意扩展接口；
5. **字段描述具体：** 写明单位、时区、长度和证据要求；
6. **控制嵌套深度：** 过深的结构难以维护和排错；
7. **为版本留位置：** 重要契约加入 `schema_version`。

## 4. 结构验证不等于业务验证

```mermaid
flowchart TD
    A[模型输出] --> B{JSON 结构正确？}
    B -->|否| C[拒绝或重新生成]
    B -->|是| D{业务规则正确？}
    D -->|否| E[返回具体错误]
    D -->|是| F{事实可追溯？}
    F -->|否| G[标记待确认]
    F -->|是| H[进入后续流程]
```

应用端应先验证日期是真实存在的日历日期。统一成 `YYYY-MM-DD` 后可以按字符串比较起止顺序。下面的 `sourceIds` 由服务端按当前用户权限生成。编号通过校验后，还要读原文核对条目的说法，例如一条“已合并”的 PR 只能证明合并。

```ts
function validateReport(report: WeeklyReport, sourceIds: Set<string>) {
  if (report.period.start > report.period.end) {
    throw new Error("时间范围无效");
  }
  for (const item of report.achievements) {
    if (!sourceIds.has(item.source_id)) {
      throw new Error(`来源不存在或不可访问: ${item.source_id}`);
    }
  }
}
```

## 5. Schema 演进

修改字段会影响调用方。新增必填字段、修改枚举或改变类型都可能造成破坏性变更。为 Schema 建立版本，并让旧消费者有迁移窗口。

| 变化 | 风险 | 建议 |
| --- | --- | --- |
| 新增可空字段 | 按旧 Schema 严格验收的消费者会拒收新字段 | 先升级消费者或协商版本，再让生产者输出 |
| 新增必填字段 | 高 | 发布新版本并迁移 |
| 删除枚举值 | 高 | 先停止产生，再迁移历史数据 |
| 字符串改数组 | 高 | 新字段并行过渡 |

## 6. 常见错误

- 把所有字段都设成可选，导致结果无法使用；
- 用长字符串承载本应结构化的数据；
- 只验证 JSON 格式，不验证业务权限和事实；
- Schema 频繁变化却没有版本；
- 把模型拒答、工具错误和业务空结果混成同一种返回。

## 7. 完成练习

为周报中的“风险”设计 Schema，至少包含影响等级、事实依据、负责人、下一步和确认状态。再写三条应用端业务校验，确保合法 JSON 也不能绕过业务规则。

## 参考资料

- [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [JSON Schema](https://json-schema.org/learn/getting-started-step-by-step)

[← 上一篇](./01-上下文工程.md) · [下一篇：工具设计 →](./03-工具设计.md)

# 多群 / 多人设

这个目录放**按群区分的人设**，配合根目录的 `personas.json` 使用。

## 怎么用

1. 新建一个人设文件，比如 `personas/tech.md`（内容写法同 `persona.md`，
   `#` 开头的行为注释）
2. 在根目录 `personas.json` 里把群号指过去：

```json
{
  "1137566106": "tech",
  "981513728": "game"
}
```

3. 重启 `bot.py`（或群里发 `/persona tech` 立即切换）

## 解析优先级

```
personas.json[群号] → personas/<id>.md      ← 群专属
        ↓ 没有映射 / 文件不存在
persona.md                                  ← 默认
        ↓ 不存在
内置默认 DEFAULT_SYSTEM_PROMPT
```

## 群内命令（群主 / 管理员 / SUPERUSER）

| 命令 | 作用 |
|---|---|
| `/persona` | 看本群当前用的人设 + 可用列表 |
| `/persona list` | 列出可用人设 |
| `/persona tech` | 切到 `tech`，**并清空本群所有用户的上下文** |
| `/persona default` | 恢复默认人设（会删掉 personas.json 里该群的映射） |

> 切换人设会清上下文：否则旧人格的对话会残留，看起来像"换了人设但语气没变"。

## 约定

| 项 | 说明 |
|---|---|
| 文件名 = 人设 id | `personas/tech.md` → id 是 `tech` |
| 同一人设可复用 | 多个群在 `personas.json` 里指向同一个 id 即可 |
| 本目录的 `README.md`、`_开头的文件`、带点的文件名 | 不会被当作人设列出 |
| `personas.json` | 含群号，已在 `.gitignore` 里，不会入库 |

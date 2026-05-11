# Task Rewrite: WEB-share #1

**Issue**: #1
**Title**: 左侧列表的名称。
**Repo**: ttmouse/WEB-share

**Analysis Date**: 2026-05-11

---

## Issue Summary

在左侧的项目列表里面，现在用的是页面的原始名称。希望能够增加一个改名称的功能，相当于是别名。改的不是网页文件的原始名称。是改成一个用户更好去理解，更好去检索搜索的一个名称。

---

## Code Verification

**File**: `src/components/HTMLPreviewManager.tsx`

**Interface**:
```typescript
interface HtmlFile {
  name: string
  ctime: string
}
```

**Rendering**:
```typescript
{file.name.replace(/\.(html|tsx)$/, '')}
```

**结论**：功能未实现。`HtmlFile` 接口无 alias 字段，渲染逻辑无别名支持。

---

## Harness Verification

- `AGENTS.md`: 未提及 alias 功能
- `.harness/commands.md`: 未提及 alias 功能

**结论**：功能未记录，非重复 Issue。

---

## Decision

**Action**: `dispatch`

**Reason**: 功能真实缺失，需要实现。

---

## Tasks (generated)

1. 扩展 `HtmlFile` 接口，增加 `alias` 字段（可选）
2. 修改列表渲染逻辑，优先显示 alias，无 alias 时显示 name
3. 增加别名编辑功能（双击/右键菜单/编辑按钮）
4. 别名数据持久化到 localStorage
5. 更新 `/fileList.json` 生成逻辑，支持 alias 字段（可选）
6. 运行 `npm run build` 验证构建通过

---

## Allowed Files

- `src/components/HTMLPreviewManager.tsx`
- `src/data/types.ts` (如有)
- `scripts/generate-file-list.js` (如需后端支持)

---

## Forbidden Scope

- 不允许修改数据模型核心结构
- 不允许修改 API 接口
- 不允许修改认证/权限逻辑
- 不允许新增架构

---

## Acceptance Criteria

- 构建通过
- 别名功能可正常使用
- 未改变现有功能行为

---

## Verification Command

```bash
npm run build
```

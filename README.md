# agent-skills

agent-skills는 직접 만들어 쓰는 에이전트 스킬을 모아 둔 저장소입니다. Claude Code와 Codex에서 씁니다.

| 스킬 | 하는 일 | 부르는 방법 |
|---|---|---|
| [mad-translate-book](skills/mad-translate-book/SKILL.md) | 영어 EPUB을 한국어로 번역하고 단어마다 뜻을 붙여 결과 파일을 만듭니다. Python 3.9 이상이 필요합니다. | `/mad-translate-book <EPUB 경로>` |
| [mad-korean-docs](skills/mad-korean-docs/SKILL.md) | README, 보고서, 공지 같은 한국어 문서를 담백하게 씁니다. | 문서를 쓰거나 고칠 때 저절로 쓰임 |
| [mad-illustrate](skills/mad-illustrate/SKILL.md) | 이해하지 못한 내용을 그림을 곁들인 HTML 페이지로 설명합니다. | `/mad-illustrate <주제>` |

Codex에서는 `/` 대신 `$`를 붙입니다.

## 설치

```powershell
npx skills add madstone290/agent-skills -g
```

[skills](https://github.com/vercel-labs/skills)가 `~/.agents/skills`에 스킬을 복사하고, 고른 에이전트의 스킬 폴더에 링크를 만듭니다.

## 고치기

이 저장소에서 고쳐 GitHub에 올린 뒤 업데이트합니다. `~/.agents/skills`에 있는 것은 사본이므로 직접 고치지 않습니다.

```powershell
npx skills update -g
```

## 라이선스

[MIT](LICENSE)

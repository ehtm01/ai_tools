# ai_tools

필요에 의해 직접 만드는 AI 도구 모음집 (주로 Claude Code 활용).
도구마다 폴더 하나로 독립되어 있고, 각 폴더의 `README.md`에 사용법이 있습니다.

## 구성

| 도구 | 설명 |
|------|------|
| [`claude/sticky-notes-daily`](claude/sticky-notes-daily) | Windows 스티커 메모를 매일 자동 갱신 (오늘 날짜·D-day·할 일 이월) |

> 새 도구가 생기면 위 표에 한 줄, 그리고 해당 폴더에 `README.md`를 추가합니다.

## 폴더 구조

```
ai_tools/
├─ README.md           ← 이 파일 (전체 색인)
├─ .gitignore          ← 공통 무시 규칙
└─ claude/             ← Claude로 만든 도구들
   └─ sticky-notes-daily/
      ├─ README.md      ← 도구별 상세 사용법
      ├─ daily_sticky.py
      ├─ config.example.json
      └─ run.example.bat
```

(나중에 `codex/`, `gemini/` 같은 다른 모델 폴더를 같은 방식으로 추가할 수 있습니다.)

## 새 도구 추가 규칙

1. 적절한 모델 폴더(예: `claude/`) 아래 **도구 폴더 하나**로 만든다.
2. 폴더 안에 `README.md`(사용법) + 코드 + `*.example.*` 템플릿을 둔다.
3. **개인 경로·계정 정보·로그·캐시·DB 백업은 커밋하지 않는다.**
   실제 설정은 `config.json` 등으로 두고 `.gitignore`로 제외, 공유용은 `*.example.*`로.
4. 이 README의 **구성** 표에 한 줄 추가한다.

## 주의 (개인정보)

이 리포는 공개됩니다. 커밋 전 `git status`로 **개인 데이터(설정·로그·백업·캐시)가
올라가지 않는지** 항상 확인하세요. 공통 무시 규칙은 루트 [`.gitignore`](.gitignore)에 있습니다.

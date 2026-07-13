# Windows WSL2 및 VS Code 기반 Hermes Agent 설치 가이드

> Windows PC에 내장된 Linux 환경(WSL2)을 활성화하고 VS Code와 연동한 뒤, Hermes Agent를 설치하여 Discord에서 원격으로 명령을 전달하는 전체 과정을 정리한 문서입니다.

---

## 1. 구성 개요

최종 구성은 다음과 같습니다.

```text
Windows PC (VS Code + WSL 확장)
└─ WSL2 (Ubuntu 환경)
   └─ Hermes Agent 봇 (Hermes Gateway)
      ├─ 연결된 언어 모델 호출 (Nous Portal 등)
      ├─ 터미널 명령어 실행 및 파일 제어
      └─ 결과를 Discord로 반환
```

### 각 구성요소의 역할

| 구성요소           | 역할                                                                               |
| ------------------ | ---------------------------------------------------------------------------------- |
| Windows PC         | VS Code를 통해 코딩 및 전체 작업을 제어하는 메인 환경                              |
| WSL2 (Ubuntu)      | Hermes Agent가 실제 명령어(Python, Node.js 등)를 실행하는 독립된 Linux 환경        |
| VS Code + WSL 확장 | Windows 환경에서 WSL2 내부의 소스코드와 터미널을 심리스하게 편집하고 조작하는 도구 |
| Hermes Agent       | 서버 명령 실행, 파일 처리, 웹 검색 등을 수행하는 핵심 에이전트                     |
| Hermes Gateway     | Discord 메시지와 WSL2 내부의 Hermes Agent를 연결해 주는 교량 역할                  |

---

## 2. 1단계: WSL2 및 VS Code 연동 설정

Windows 환경에서 Linux 기반 개발 인프라를 구축하는 첫 단계입니다.

### 1. WSL2 및 Ubuntu 설치

1. Windows 시작 버튼을 누르고 **PowerShell**을 검색한 뒤, 우클릭하여 **'관리자 권한으로 실행'**합니다.
2. 아래 명령어를 입력하고 `Enter`를 누릅니다.
    ```powershell
    wsl --install
    ```
3. 설치가 완료되면 **PC를 재부팅**합니다.
4. 재부팅 후 자동으로 Ubuntu 터미널 창이 열립니다. 안내에 따라 사용할 Linux 사용자 이름(예: `chlwodud0327`)과 비밀번호를 설정합니다.

### 2. VS Code 연동

1. Windows에서 VS Code를 실행합니다.
2. 좌측 메뉴의 **확장(Extensions)** 아이콘을 클릭하고 **WSL** (Microsoft 공식 제공) 확장을 검색하여 설치합니다.
3. 설치가 끝나면 VS Code 좌측 하단의 파란색 **`><` 아이콘**(원격 창 열기)을 클릭한 뒤, **Connect to WSL**을 선택합니다.
4. 이제 VS Code 상단 메뉴에서 `Terminal -> New Terminal`을 열면, Windows가 아닌 **WSL2 Ubuntu 터미널(bash)**이 활성화됩니다. 이후 모든 명령은 이 터미널에서 실행합니다.

### 3. systemd 활성화 (필수)

Hermes 백그라운드 서비스(Gateway)가 상시 작동하려면 systemd 기능이 필요합니다. VS Code의 Ubuntu 터미널에서 다음 명령을 실행합니다.

```bash
sudo nano /etc/wsl.conf
```

편집기가 열리면 아래 내용을 그대로 입력합니다.

```ini
[boot]
systemd=true
```

`Ctrl + O` (저장) -> `Enter` (확인) -> `Ctrl + X` (종료)를 눌러 빠져나옵니다.
그 후 Windows PowerShell을 관리자 권한으로 열어 `wsl --shutdown`을 실행하여 WSL을 완전히 재시작해 줍니다.

---

## 3. 2단계: 필수 패키지 및 Hermes Agent 설치

VS Code 내 내장 터미널(Ubuntu)에서 진행합니다.

### 필수 의존성 패키지 설치

```bash
sudo apt update

sudo apt install -y \
  git \
  curl \
  xz-utils \
  openssh-server \
  tmux \
  ripgrep
```

### SSH 서비스 활성화

```bash
sudo systemctl enable --now ssh
```

### Hermes Agent 설치 및 환경 변수 적용

```bash
curl -fsSL [https://hermes-agent.nousresearch.com/install.sh](https://hermes-agent.nousresearch.com/install.sh) | bash
source ~/.bashrc
```

### 초기 설정 (Quick Setup) 단계별 선택 가이드

명령어 등록 확인 후 `hermes`를 실행하거나 설치 스크립트 도중 나오는 인터랙티브 메뉴에서 다음과 같이 설정합니다.

1. **Setup Mode**: `Quick Setup` 선택 (Nous Portal을 통해 빠르고 간편하게 인증)
2. **Model**: 무료 모델 레이블 선택 (예: `tencent/hy3:free` 또는 `stepfun/step-3.7-flash:free`)
3. **Tools**: 개발 및 웹 제어 중심의 도구 체크
    - `[✓] Web search & extract`
    - `[✓] Browser automation`
4. **Execution Environment**: `Keep current (local)` 또는 `Local` 선택 (WSL2 Ubuntu 환경 내부에서 직접 작동하도록 설정)
5. **Messaging Platform**: `Skip — set up later` (Discord 연동은 4부에서 독립적으로 진행하므로 건너뜁니다.)

최종 설치 상태 검증:

```bash
hermes doctor
```

> **참고**: Discord 연동 전이므로 `discord.py not installed` 등의 경고가 발생하는 것은 정상입니다.

---

## 4. 3단계: Discord 봇 생성 및 설정

Windows 웹 브라우저를 열고 **Discord Developer Portal**에 접속합니다.

1. **애플리케이션 생성**: `New Application` -> 이름 입력(예: `Hermes Agent WSL`) -> 약관 동의 후 `Create`
2. **인텐트 활성화**: 왼쪽 메뉴에서 `봇(Bot)` 탭으로 이동한 뒤 아래로 스크롤하여 **특권 게이트웨이 인텐트(Privileged Gateway Intents)** 항목을 설정합니다.
    - 프레즌스 인텐트 (Presence Intent): **OFF**
    - 서버 멤버 인텐트 (Server Members Intent): **ON**
    - 메시지 콘텐츠 인텐트 (Message Content Intent): **ON** (**필수**)
3. **봇 토큰 발급**: 동일한 `봇` 페이지 상단의 `토큰 초기화(Reset Token)` 버튼을 누르고 비밀번호/OTP 인증 후 생성된 **토큰 스트링을 복사**하여 메모장에 임시 저장합니다. (외부 유출 절대 금지)

---

## 5. 4단계: Ubuntu WSL2에서 Discord Gateway 연결

다시 VS Code의 Ubuntu 터미널로 돌아와 설정을 마무리합니다.

### 1. Gateway 설정 명령어 실행

```bash
hermes gateway setup
```

### 2. 인터랙티브 입력 가이드

- **Platform**: 방향키로 `Discord` 이동 후 `Space`로 체크, `Enter`로 확정
- **Discord bot token**: 방금 메모장에 복사해 둔 봇 토큰을 우클릭으로 붙여넣고 `Enter`
- **Allowed user IDs or usernames**: 본인의 Discord 고유 숫자 ID를 입력합니다.
    - _ID 확인법_: Discord 앱 -> 사용자 설정 -> 고급 -> **개발자 모드 ON** 전환 후, 내 프로필 우클릭 -> **'사용자 ID 복사'** 실행
- **Home channel ID**: 아직 서버에 봇을 초대하지 않았으므로 입력하지 않고 그냥 `Enter`로 패스합니다. (나중에 채팅방에서 `/sethome` 명령어로 등록 가능)

### 3. 백그라운드 서비스 등록

설정 마지막에 자동 실행 및 서비스 등록 여부를 묻는 질문이 나옵니다.

- `Start the gateway now? [Y/n]` -> `Enter` (Yes)
- `Start the gateway automatically on login/boot as a systemd service? [Y/n]` -> `Enter` (Yes)
- **Service Type**: `User service` 선택 (sudo 권한 없이 계정 레벨에서 깨끗하게 관리되며, WSL2가 켜질 때 백그라운드에서 함께 상시 구동됩니다.)

### 4. Gateway 구동 상태 검증

```bash
hermes gateway status
```

정상 작동 시 `Active: active (running)` 및 `User gateway service is running` 메시지가 출력됩니다.

실시간 로그 확인:

```bash
tail -f ~/.hermes/logs/gateway.log
```

로그 마지막에 `[Discord] Connected as Hermes Agent` 및 `discord connected`가 찍히면 완벽하게 연결된 것입니다.

---

## 6. 5단계: Discord 서버에 봇 초대 및 권한 부여

1. Discord Developer Portal 웹페이지 좌측 메뉴에서 `설치(Installation)` 탭을 클릭합니다.
2. `기본 설치 설정` -> `길드 설치(Guild Install)` 하위 항목의 **스코프(Scopes)**를 다음과 같이 지정합니다.
    - `[✓] applications.commands` (슬래시 명령 활성화)
    - `[✓] bot` (서버에 봇 계정 추가)
3. **봇 권한(Permissions)** 설정에서 다음 7가지 필수 권한만 체크합니다. (보안을 위해 _관리자(Administrator)_ 권한은 체크 해제합니다.)
    - 채널 보기 (View Channels)
    - 메시지 보내기 (Send Messages)
    - 링크 삽입 (Embed Links)
    - 파일 첨부 (Attach Files)
    - 메시지 기록 보기 (Read Message History)
    - 스레드에서 메시지 보내기 (Send Messages in Threads)
    - 반응 추가 (Add Reactions)
4. 페이지 위쪽의 **Discord 제공 링크** 항목에서 설치 링크를 복사하여 새 브라우저 탭에 붙여넣습니다.
5. 봇을 추가할 대상 Discord 서버를 선택하고 승인 및 CAPTCHA 인증을 마치면 서버 멤버 목록에 봇이 온라인 상태로 나타납니다.

---

## 7. WSL 개발 환경 커스텀 활용 가이드

연동이 완료되면 Discord 채널에서 `@Hermes Agent 안녕` 문구로 테스트를 진행합니다. VS Code 내부 인프라와 결합되었기 때문에 다음과 같은 고도화된 자동화 워크플로우 명령이 가능합니다.

### 1. 개발 및 실행 환경 제어

- **명령 예시**: `"@Hermes Agent 현재 WSL2에 구성된 Python 가상환경 리스트와 Node.js 프로세스 구동 상태를 요약해줘."`
- **명령 예시**: `"@Hermes Agent 프로젝트 루트에 있는 package.json 파일을 읽고 필요한 패키지들이 누락 없이 설치되어 있는지 체크해줘."`

### 2. 형상 관리 및 자동화 스크립트 모니터링

- **명령 예시**: `"@Hermes Agent 현재 작업 디렉터리의 git status를 확인하고, 최근에 변경된 스크립트 파일들에서 문법적 오류가 없는지 분석해줘."`
- **명령 예시**: `"@Hermes Agent Jira 이슈 상태 연동 및 GitLab 브랜치 생성 트리거용 백그라운드 자동화 스크립트의 최근 로그 50줄을 분석해서 에러를 찾아줘."`

### 3. 작업 단위별 스레드 분리 권장 (컨텍스트 관리)

Discord의 특성을 활용해 하나의 대화방에서 작업을 이어가지 말고, **주제별로 스레드를 생성**하여 에이전트를 호출하면 대화 문맥(Context)이 꼬이지 않고 깔끔하게 유지됩니다.

- **스레드 A**: `Jira-GitLab 연동 스크립트 디버깅`
- **스레드 B**: `Node.js 의존성 패키지 취약점 점검`
- **스레드 C**: `서버 리소스 및 프로세스 정기 점검`

---

## 8. 문제 해결 (Troubleshooting)

### 1. `hermes gateway start` 시 systemd 관련 에러가 발생할 때

- **원인**: WSL2 내부에서 systemd가 정상적으로 활성화되지 않았기 때문입니다.
- **해결**: WSL 터미널에서 `cat /etc/wsl.conf`를 실행하여 `systemd=true`가 올바르게 들어가 있는지 확인하고, Windows PowerShell에서 `wsl --shutdown` 후 다시 VS Code를 켜서 진입하십시오.

### 2. 봇이 온라인인데 멘션(@)을 해도 읽지 못하거나 대답이 없을 때

- **원인**: Discord Developer Portal에서 메시지 컨텐츠 권한이 누락되었거나 본인 ID가 화이트리스트에 없을 확률이 높습니다.
- **해결**: Developer Portal의 `봇` 탭에서 **Message Content Intent**가 켜져 있는지 재확인하고, WSL 터미널에서 `~/.hermes/.env` 파일을 열어 `ALLOWED_USERS` 항목에 본인의 숫자 ID가 정확히 기입되었는지 점검하십시오.

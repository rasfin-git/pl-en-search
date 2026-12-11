# Plant English Name Lookup (GitHub Actions)

식물 학명(1개)을 입력하면 아래 7개 사이트에서 English / common / vernacular name을 조회하고, 결과를 **GitHub Actions Job Summary**에 출력합니다.

## 조회 대상 (고정 순서)

1. 국가표준식물목록 (KPNI) - https://www.nature.go.kr/kpni/index.do
2. GBIF - https://www.gbif.org/
3. MPNS - https://mpns.science.kew.org/mpns-portal/
4. ITIS - https://www.itis.gov/
5. USDA Plants Database - https://plants.sc.egov.usda.gov/
6. NCBI Taxonomy Browser - https://www.ncbi.nlm.nih.gov/datasets/taxonomy/browser/
7. iNaturalist - https://www.inaturalist.org/taxa

## 출력 규칙

- 결과 표는 `Source`, `English/Common/Vernacular name(s)` 2열만 출력
- 접속 불가/검색 실패: `확인불가`
- 검색 성공했지만 영문명 없음: `없음`
- 참고문헌은 Vancouver 스타일로 7개 소스 모두 포함
- 실패한 소스는 참고문헌 끝에 `확인불가: 접속 불가 또는 검색 실패` 메모 포함
- 참고문헌의 학명은 가능하면 명명자 포함 전체 학명을 사용

## GitHub에 올리는 방법 (처음 1회)

### 1. GitHub 저장소 만들기
1. GitHub에 로그인합니다.
2. 우측 상단 `+` → `New repository` 클릭
3. Repository name 입력 (예: `plant-english-name-lookup`)
4. `Public` 또는 `Private` 선택
5. **"Add a README file"은 체크하지 마세요** (이미 로컬에 파일이 있음)
6. `Create repository` 클릭

### 2. 로컬 코드를 GitHub에 업로드
프로젝트 폴더에서 터미널(PowerShell)을 열고 아래 명령을 실행합니다.

```powershell
git init
git add .
git commit -m "Initial commit: plant English name lookup action"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO>.git
git push -u origin main
```

> `<YOUR_USERNAME>`, `<YOUR_REPO>`를 본인 저장소 정보로 바꾸세요.

#### Git이 설치되어 있지 않은 경우
- https://git-scm.com/download/win 에서 Git for Windows 설치 후 다시 실행하세요.
- 설치 후 처음 1회 설정:
  ```powershell
  git config --global user.name "Your Name"
  git config --global user.email "you@example.com"
  ```

#### GitHub 로그인/인증 오류가 나는 경우
- `git push` 시 브라우저 로그인 창이 뜨면 로그인하면 됩니다.
- 또는 GitHub Personal Access Token(PAT)을 사용하세요.
  - GitHub → `Settings` → `Developer settings` → `Personal access tokens` → `Tokens (classic)` → `Generate new token`
  - `repo` 권한 체크 후 생성
  - push 시 비밀번호 자리에 토큰 입력

### 3. (선택) GitHub 웹 UI로 직접 업로드하는 방법 (Git 없이)
1. GitHub 저장소 페이지에서 `Add file` → `Upload files`
2. 이 프로젝트의 파일/폴더를 드래그 앤 드롭
   - `.github/workflows/lookup.yml` 폴더 구조가 유지되도록 업로드해야 합니다.
3. `Commit changes` 클릭

> 폴더 구조가 깨지기 쉬우므로 가능하면 Git 사용을 권장합니다.

## GitHub Actions 설정 및 실행 방법

이 프로젝트는 별도 서버/배포 없이 GitHub Actions만으로 동작합니다.

### 1. Actions 활성화 확인
1. GitHub 저장소 페이지 → `Actions` 탭 클릭
2. 처음이라면 워크플로우 활성화(Enable workflows) 버튼이 보일 수 있음 → 활성화

### 2. 워크플로우 실행 (학명 조회)
1. 저장소 → `Actions` 탭
2. 왼쪽에서 **`Plant English Name Lookup`** 워크플로우 선택
3. 오른쪽 `Run workflow` 버튼 클릭
4. `scientific_name` 입력 (예: `Panax ginseng`)
5. `Run workflow` 클릭

### 3. 결과 확인
1. 실행된 workflow run 클릭
2. `lookup` job 클릭
3. 실행 로그 하단 또는 Summary 페이지에서 결과 확인
   - 결과는 **Job Summary**에 마크다운으로 출력됩니다.

## 로컬에서 테스트 (선택)

Python이 설치되어 있다면 로컬에서도 실행할 수 있습니다.

```powershell
python -m pip install -r requirements.txt
python -m src.main --name "Panax ginseng" --summary summary.md
```

- `summary.md`에 Actions Summary와 동일한 형식의 결과가 저장됩니다.
- 콘솔에도 동일한 내용이 출력됩니다.

## 참고 사항

- 일부 사이트(KPNI, MPNS, USDA)는 웹 페이지 구조 변경/동적 UI/접속 제한으로 조회가 실패할 수 있습니다.
- 조회 실패 시 표에는 `확인불가`로 표시되며, 참고문헌에는 실패 메모가 붙습니다.
- 검색은 성공했지만 영문명이 없으면 표에는 `없음`으로 표시됩니다.
- 본 도구는 공개 웹페이지/API를 조회하여 결과를 정리하며, 사이트 정책/가용성에 따라 결과가 달라질 수 있습니다.

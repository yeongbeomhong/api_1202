# External Files Guide - 헷갈리지 않게!

**중요**: `external/` 폴더가 2개 있어서 헷갈릴 수 있습니다. 이 문서로 명확하게 정리합니다.

---

## 📁 두 개의 external 폴더

### 1. `/home/seung/base_v2i/external/` ❌ 개발용
**위치**: 메인 프로젝트 루트
**용도**: 개발 및 테스트할 때만 사용
**크기**: ~1.2 GB (SF2, DDSP 모델 등)

```
/home/seung/base_v2i/
├── src/                          # 개발 코드
├── external/                     # ❌ 개발용 파일들
│   ├── sf2/                      #    (여기서 직접 작업)
│   ├── ddsp_guitar/
│   └── irs/
└── shared_v2i_mvp_1127/         # 배포 패키지
```

### 2. `/home/seung/base_v2i/shared_v2i_mvp_1127/external/` ✅ 배포용
**위치**: shared 패키지 안
**용도**: 동료에게 공유할 때 사용 (완전한 독립 실행 패키지)
**크기**: ~1.2 GB (모든 의존성 포함)

```
/home/seung/base_v2i/shared_v2i_mvp_1127/
├── modules/                      # 실행 코드
├── external/                     # ✅ 배포용 파일들
│   ├── sf2/                      #    (모든 것 포함)
│   ├── ddsp_guitar/
│   └── irs/
└── test_*.py                     # 테스트 스크립트
```

---

## 🎯 동료에게 전달할 때

### ✅ 이것만 주면 됩니다:

```bash
# 전달할 폴더
/home/seung/base_v2i/shared_v2i_mvp_1127/

# 압축해서 전달
cd /home/seung/base_v2i
tar -czf v2i_mvp_1127.tar.gz shared_v2i_mvp_1127/
```

### ❌ 이것은 주지 마세요:

```bash
# 개발 폴더 - 전달 불필요
/home/seung/base_v2i/src/
/home/seung/base_v2i/external/
/home/seung/base_v2i/tests/
```

---

## 🤔 왜 2개가 필요한가요?

### 개발 시나리오:

```
개발할 때:
1. /home/seung/base_v2i/src/ 에서 코드 수정
2. /home/seung/base_v2i/external/ 의 파일 사용
3. 테스트 실행

배포할 때:
4. 수정된 코드를 shared_v2i_mvp_1127/modules/ 에 복사
5. shared_v2i_mvp_1127/external/ 에도 파일 있는지 확인
6. shared_v2i_mvp_1127/ 폴더만 압축해서 전달
```

---

## 📦 shared_v2i_mvp_1127 = 완전한 독립 패키지

### 특징:
✅ **모든 것 포함**: 코드 + 모델 + 샘플 (1.2 GB)
✅ **독립 실행**: 다른 폴더 필요 없음
✅ **포터블**: 어디서든 실행 가능

### 구조:
```
shared_v2i_mvp_1127/  (이 폴더만 있으면 됨!)
│
├── modules/                      # Python 코드
│   ├── ddsp_renderer_withpiano.py
│   ├── pipeline_full_withpiano.py
│   └── ...
│
├── external/                     # 모든 의존성 파일
│   ├── sf2/                      # 피아노 & 베이스 샘플
│   │   ├── Steinway_Model_C.sf2           (21 MB)
│   │   ├── [GD] Steinway Model D274.sf2   (731 MB)
│   │   └── FluidR3_GM.sf2                 (142 MB)
│   │
│   ├── ddsp_guitar/              # 기타 모델
│   │   └── checkpoints/
│   │       └── unified.ckpt               (343 MB)
│   │
│   └── irs/                      # Cabinet IRs
│       ├── kalthallen/
│       ├── guitarhack/
│       └── catharsis/
│
├── third_party/                  # BasicPitch 모델
│   └── basic_pitch/
│
├── test_*.py                     # 테스트 스크립트
├── api.py                        # API 서버
├── README.md                     # 사용 가이드
└── UPDATES_v1127.md             # 최신 업데이트
```

---

## 🚀 동료가 받은 후 사용법

### 1. 압축 풀기
```bash
tar -xzf v2i_mvp_1127.tar.gz
cd shared_v2i_mvp_1127/
```

### 2. 의존성 설치 (딱 하나만!)
```bash
conda install -y -c conda-forge fluidsynth
```

### 3. 테스트
```bash
# 바로 실행 가능!
python3 test_piano_dynamic_selection.py
python3 test_guitar_pipeline_only.py
```

### 4. API 사용
```python
from modules.pipeline_full_withpiano import FullV2IPipeline

pipeline = FullV2IPipeline()
result = pipeline.run(
    audio_file="humming.wav",
    instrument="piano",
    text_prompt="bright piano"
)
```

---

## 💡 핵심 포인트

### 동료에게 전달:
```
✅ shared_v2i_mvp_1127/ 폴더만 전달
✅ 이 안에 external/ 폴더 포함됨
✅ 완전한 독립 실행 패키지
```

### 동료가 알 필요 없는 것:
```
❌ /home/seung/base_v2i/external/ (개발용)
❌ /home/seung/base_v2i/src/ (개발용)
❌ 나머지 폴더들 (개발용)
```

---

## 🔍 확인 방법

### 동료가 받은 패키지에서:

```bash
cd shared_v2i_mvp_1127/

# 1. external 폴더 있는지 확인
ls external/
# 출력: ddsp_guitar  irs  sf2

# 2. SF2 파일들 있는지 확인
ls external/sf2/
# 출력:
# [GD] Steinway Model D274.sf2  (731 MB)
# FluidR3_GM.sf2                (142 MB)
# Steinway_Model_C.sf2          (21 MB)

# 3. DDSP 기타 모델 있는지 확인
ls external/ddsp_guitar/checkpoints/
# 출력: unified.ckpt (343 MB)

# 4. 코드가 제대로 external 찾는지 확인
python3 -c "
from pathlib import Path
p = Path('external/sf2/Steinway_Model_C.sf2')
print(f'✅ Found: {p}' if p.exists() else '❌ Not found')
"
# 출력: ✅ Found: external/sf2/Steinway_Model_C.sf2
```

---

## 📝 요약 (동료에게 이렇게 설명)

### 간단 버전:
```
Q: external 폴더가 2개인데 어떤 거 써요?
A: shared_v2i_mvp_1127 폴더만 받으면 됩니다.
   그 안에 external/ 폴더가 있고, 모든 파일이 포함되어 있습니다.
   다른 external 폴더는 신경 쓰지 마세요 (개발용입니다).
```

### 자세한 버전:
```
1. shared_v2i_mvp_1127/ 폴더 = 완전한 패키지
   - 코드, 모델, 샘플 모두 포함 (1.2 GB)
   - 이것만 있으면 바로 실행 가능

2. 상위 폴더의 external/ = 개발용
   - 저 (개발자)만 사용
   - 동료는 신경 쓸 필요 없음

3. 사용법:
   - shared_v2i_mvp_1127/ 폴더로 이동
   - conda install fluidsynth
   - python3 test_piano_dynamic_selection.py
   - 끝!
```

---

## 🎯 체크리스트 (동료용)

전달받은 패키지 확인:

- [ ] `shared_v2i_mvp_1127/` 폴더 있음
- [ ] `external/sf2/` 안에 3개 SF2 파일 있음 (894 MB)
- [ ] `external/ddsp_guitar/checkpoints/unified.ckpt` 있음 (343 MB)
- [ ] `external/irs/` 폴더 있음
- [ ] `modules/` 안에 Python 파일들 있음
- [ ] `test_*.py` 파일들 있음
- [ ] FluidSynth 설치됨
- [ ] 테스트 실행 성공

모두 체크되면 ✅ 준비 완료!

---

## 🆘 문제 해결

### "external 폴더를 못 찾아요"
```bash
# 현재 위치 확인
pwd
# /home/username/shared_v2i_mvp_1127 이어야 함

# external 폴더 확인
ls -la external/
# sf2, ddsp_guitar, irs 폴더가 보여야 함
```

### "SF2 파일이 없다고 나와요"
```bash
# SF2 파일 크기 확인 (있는지 + 제대로 복사되었는지)
du -sh external/sf2/*
# 21M   Steinway_Model_C.sf2
# 731M  [GD] Steinway Model D274.sf2
# 142M  FluidR3_GM.sf2
```

### "모델을 못 찾아요"
```bash
# DDSP 기타 모델 확인
ls -lh external/ddsp_guitar/checkpoints/unified.ckpt
# -rw-r--r-- ... 343M ... unified.ckpt
```

---

**작성일**: 2024년 11월 29일
**버전**: v1127
**대상**: shared_v2i_mvp_1127 패키지 사용자

**핵심**: `shared_v2i_mvp_1127/` 폴더만 있으면 모든 것이 작동합니다! 🎉

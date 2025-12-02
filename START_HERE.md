# 🚀 여기서 시작하세요!

**v1127 Voice-to-Instrument 패키지**

---

## ✅ 1분 체크리스트

받은 패키지가 제대로 되어 있는지 확인:

```bash
cd shared_v2i_mvp_1127/

# 필수 폴더 확인
ls modules/      # ✅ Python 코드
ls external/     # ✅ 모델 & 샘플 파일
ls test_*.py     # ✅ 테스트 스크립트
```

**모두 보이면 ✅ 준비 완료!**

---

## 🎯 빠른 시작 (3단계)

### 1️⃣ 의존성 설치 (딱 하나!)
```bash
conda install -y -c conda-forge fluidsynth
```

### 2️⃣ 테스트 실행
```bash
python3 test_piano_dynamic_selection.py
```

**예상 출력**:
```
Testing Dynamic Piano Selection
================================
Test 1/10: Default (no prompt)
  Expected: Model C, Actual: Model C ✅
...
Summary: Passed: 10/10
```

### 3️⃣ API 사용
```python
from modules.pipeline_full_withpiano import FullV2IPipeline

pipeline = FullV2IPipeline()
result = pipeline.run(
    audio_file="my_humming.wav",
    instrument="piano",
    text_prompt="bright clean piano"
)
```

**끝!** 🎉

---

## ❓ 자주 묻는 질문

### Q1: `external` 폴더가 어디 있나요?
**A**: 이미 이 폴더 안에 있습니다!

```bash
ls external/sf2/
# Steinway_Model_C.sf2 (22 MB) ← 기본 드라이 피아노
# [GD] Steinway Model D274.sf2 (731 MB) ← 웻 콘서트 피아노
# FluidR3_GM.sf2 (142 MB) ← 베이스

# 총 3개 파일 (894 MB) 모두 포함됨 ✅
```

### Q2: 다른 파일이나 폴더가 더 필요한가요?
**A**: 아니요! 이 `shared_v2i_mvp_1127/` 폴더만 있으면 됩니다.

### Q3: 상위 디렉토리에도 `external/` 폴더가 있던데요?
**A**: 그건 개발용입니다. 신경 쓰지 마세요.
이 패키지 안의 `external/` 폴더만 사용됩니다.

### Q4: 어떤 악기가 지원되나요?
**A**:
- 🎸 **Guitar** (DDSP 신경망 합성)
- 🎹 **Piano** (동적 dry/wet 선택)
- 🎵 **Bass** (Acoustic + Electric)

### Q5: 피아노 dry/wet가 뭔가요?
**A**:
- **Dry** (기본): 깨끗한 스튜디오 피아노
- **Wet** (자동): 콘서트홀 앰비언스
- 텍스트에 "hall", "reverb", "concert" 등이 있으면 자동 wet 선택
=> instrument = piano, text_prompt = hall/reverb/concert + etc words. => wet piano로 렌더링.

---

## 📁 폴더 구조 (간단히)

```
shared_v2i_mvp_1127/  ← 이 폴더만 있으면 됨!
│
├── modules/          ← Python 코드
├── external/         ← 모델 & 샘플 (1.2 GB)
├── third_party/      ← BasicPitch 모델
├── test_*.py         ← 테스트 스크립트
└── *.md              ← 문서들
```

---

## 📖 더 알아보기

- **[EXTERNAL_FILES_GUIDE.md](EXTERNAL_FILES_GUIDE.md)** - external 폴더 설명 (자세히)
- **[UPDATES_v1127.md](UPDATES_v1127.md)** - 최신 기능 업데이트
- **[QUICK_SUMMARY_1127.md](QUICK_SUMMARY_1127.md)** - 빠른 요약
- **[README.md](README.md)** - 완전한 사용 가이드

---

## 🧪 모든 테스트 실행

```bash
# 피아노 동적 선택 (10/10 테스트)
python3 test_piano_dynamic_selection.py

# 기타 IR 검증
python3 test_guitar_ir.py

# 각 악기 파이프라인
python3 test_guitar_pipeline_only.py
python3 test_piano_pipeline_only.py
python3 test_bass_pipeline.py
```

---

## ⚡ 빠른 예제

### Dry 피아노
```python
pipeline.run(
    audio_file="humming.wav",
    instrument="piano",
    text_prompt="bright piano"
)
# → Steinway Model C (21 MB, dry)
```

### Wet 콘서트 피아노
```python
pipeline.run(
    audio_file="humming.wav",
    instrument="piano",
    text_prompt="concert hall"
)
# → Steinway Model D274 (731 MB, wet)
```

### 디스토션 기타
```python
pipeline.run(
    audio_file="humming.wav",
    instrument="guitar",
    text_prompt="distortion delay"
)
# → DDSP Guitar + Distortion + Delay + Cabinet IR
```

### 펑크 베이스
```python
pipeline.run(
    audio_file="humming.wav",
    instrument="bass",
    text_prompt="groovy funk"
)
# → FluidR3_GM Acoustic Bass + FX
```

---

## 🆘 문제가 있나요?

1. **[EXTERNAL_FILES_GUIDE.md](EXTERNAL_FILES_GUIDE.md)** - 파일 찾기 문제
2. **[TROUBLESHOOTING_DEPLOYMENT.md](TROUBLESHOOTING_DEPLOYMENT.md)** - 일반 문제 해결
3. **[README.md](README.md)** - 전체 문서

---

## ✨ 핵심 포인트

1. ✅ **이 폴더만 있으면 됩니다** - 다른 것 필요 없음
2. ✅ **external 폴더 포함됨** - 이미 다 들어있음
3. ✅ **바로 실행 가능** - FluidSynth만 설치하면 끝
4. ✅ **완전한 독립 패키지** - 1.2 GB

---

**버전**: v1127 (2024년 11월)
**상태**: ✅ Production Ready
**문의**: 문서 확인 또는 테스트 스크립트 실행

**즐거운 음악 제작 되세요! 🎵**

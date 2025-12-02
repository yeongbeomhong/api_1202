# shared_v2i_mvp_1127 Folder Structure

**Last Updated**: Dec 2, 2024
**Package Version**: v1127

---

## 📁 Current Structure

```
shared_v2i_mvp_1127/
│
├── 📖 Documentation (5 files)
│   ├── README.md                        Main user documentation
│   ├── START_HERE.md                    Quick start (1 minute)
│   ├── EXTERNAL_FILES_GUIDE.md          External folder explained
│   ├── PACKAGE_CONTENTS.md              Package verification
│   └── PACKAGE_VERIFICATION_FINAL.md    Final verification report
│
├── 🎹 API Files (3 files)
│   ├── api.py                           Main API (command-line)
│   ├── api_http.py                      HTTP server API
│   └── test_api.py                      API tests
│
├── 🧪 Test Scripts (6 files)
│   ├── test_piano_pipeline_only.py      Piano rendering test
│   ├── test_guitar_pipeline_only.py     Guitar rendering test
│   ├── test_bass_pipeline.py            Bass rendering test
│   ├── test_piano_dynamic_selection.py  Dynamic piano selection test
│   ├── test_guitar_ir.py                Guitar IR test
│   └── verify_components.py             Component verification
│
├── ⚙️ Setup Files (2 files)
│   ├── requirements.txt                 Python dependencies
│   └── setup_external.py                External setup helper (dev only)
│
├── 📄 Legacy/Reference (1 file)
│   └── PACKAGE_CONTENTS.txt             Old format package list
│
├── 📂 Core Modules
│   ├── modules/                         Python modules (15+ files)
│   ├── third_party/                     BasicPitch, CLAP
│   └── models/                          ONNX models (BasicPitch)
│
├── 📂 External Dependencies (~1.24 GB)
│   └── external/
│       ├── ddsp_guitar/                 DDSP Guitar model (343 MB)
│       ├── sf2/                         SF2 files (894 MB)
│       └── irs/                         Cabinet IRs (4.5 MB)
│
├── 📂 Test Data
│   ├── test_samples/                    Sample audio files
│   └── test_outputs/                    Test results (auto-created)
│
├── 📂 Runtime/Cache
│   ├── data/                            Runtime data
│   ├── api_log/                         API logs
│   └── __pycache__/                     Python cache
│
└── 📂 Examples (optional)
    └── test_examples/                   Example files
```

---

## 📖 Documentation Files (5개 - 모두 필요)

| File | Purpose | When to Read |
|------|---------|--------------|
| **README.md** | Complete documentation | First time setup |
| **START_HERE.md** | 1-minute quick start | Quick reference |
| **EXTERNAL_FILES_GUIDE.md** | External folder explanation | If confused about external/ |
| **PACKAGE_CONTENTS.md** | Package verification | To verify completeness |
| **PACKAGE_VERIFICATION_FINAL.md** | Final verification report | Detailed verification |

**All 5 are essential** - Each serves a specific purpose.

---

## 🎹 API Files (3개)

| File | Purpose | Usage |
|------|---------|-------|
| **api.py** | Command-line API | `python3 api.py input.wav -i guitar` |
| **api_http.py** | HTTP server API | For web service integration |
| **test_api.py** | API tests | Verify API works |

---

## 🧪 Test Scripts (6개)

| File | Purpose | Run When |
|------|---------|----------|
| **test_piano_pipeline_only.py** | Piano rendering | First time + piano changes |
| **test_guitar_pipeline_only.py** | Guitar rendering | First time + guitar changes |
| **test_bass_pipeline.py** | Bass rendering | First time + bass changes |
| **test_piano_dynamic_selection.py** | Dynamic piano test | Verify piano selection works |
| **test_guitar_ir.py** | Guitar IR test | Verify cabinet IR works |
| **verify_components.py** | Component check | Before running pipeline |

**All are useful** - Keep for testing and verification.

---

## ⚙️ Setup Files (2개)

| File | Purpose | Status |
|------|---------|--------|
| **requirements.txt** | Python dependencies | ✅ Essential |
| **setup_external.py** | External setup helper | ⚠️ Dev only (can skip) |

**setup_external.py**: Only useful during development. Not needed for users since `external/` is already included.

---

## 📄 Legacy/Reference (1개)

| File | Purpose | Status |
|------|---------|--------|
| **PACKAGE_CONTENTS.txt** | Old format package list | ⚠️ Duplicate |

**PACKAGE_CONTENTS.txt**:
- Duplicates info in `PACKAGE_CONTENTS.md`
- Old format (plain text vs markdown)
- Can be removed or kept for compatibility

---

## 📂 Folders

### Core Code:
- **modules/** - All Python modules (keep)
- **third_party/** - BasicPitch, CLAP embeddings (keep)
- **models/** - ONNX models for BasicPitch (keep)

### Dependencies:
- **external/** - DDSP, SF2, IRs (keep - 1.24 GB)

### Test Data:
- **test_samples/** - Sample audio (keep - needed for tests)
- **test_outputs/** - Test results (auto-created, can delete)

### Runtime:
- **data/** - Runtime data (empty or auto-created)
- **api_log/** - API logs (auto-created, can delete)
- **__pycache__/** - Python cache (auto-created, can delete)

### Examples:
- **test_examples/** - Example files (optional, check contents)

---

## 🎯 Recommended Actions

### Keep As-Is (필수):
```
✅ All 5 documentation files (.md)
✅ All 3 API files (.py)
✅ All 6 test scripts (.py)
✅ requirements.txt
✅ modules/
✅ third_party/
✅ models/
✅ external/
✅ test_samples/
```

### Consider Cleaning (선택):
```
⚠️ PACKAGE_CONTENTS.txt (duplicate of .md version)
⚠️ setup_external.py (dev only, users don't need)
⚠️ test_examples/ (check if empty or unused)
⚠️ test_outputs/ (can delete, auto-recreated)
⚠️ api_log/ (can delete, auto-recreated)
⚠️ data/ (if empty, can delete)
⚠️ __pycache__/ (delete, auto-recreated)
```

---

## 📦 Minimal Package (사용자 관점)

### Absolute Minimum (동작에 필수):
```
shared_v2i_mvp_1127/
├── README.md                   ✅
├── requirements.txt            ✅
├── api.py                      ✅
├── modules/                    ✅
├── third_party/                ✅
├── models/                     ✅
└── external/                   ✅
```

### Recommended (테스트/검증 포함):
```
+ START_HERE.md
+ test_*.py (6 files)
+ test_samples/
+ verify_components.py
```

### Complete (모든 문서/참고자료):
```
+ All documentation (.md files)
+ api_http.py
+ PACKAGE_CONTENTS.txt
```

---

## 🧹 Cleanup Recommendations

### Safe to Remove:

1. **__pycache__/** (Python cache)
   ```bash
   rm -rf __pycache__/
   ```

2. **test_outputs/** (if exists, auto-recreated)
   ```bash
   rm -rf test_outputs/
   ```

3. **api_log/** (if exists, auto-recreated)
   ```bash
   rm -rf api_log/
   ```

4. **data/** (if empty)
   ```bash
   # Check first:
   ls -la data/
   # If empty:
   rm -rf data/
   ```

### Optional to Remove:

5. **PACKAGE_CONTENTS.txt** (duplicate)
   - Keep if you prefer plain text format
   - Remove if using PACKAGE_CONTENTS.md

6. **setup_external.py** (dev only)
   - Users don't need this (external/ already included)
   - Keep if you plan to develop

7. **test_examples/** (check contents first)
   ```bash
   ls -la test_examples/
   # If unused examples, can remove
   ```

---

## ✅ Recommended Final Structure

```
shared_v2i_mvp_1127/
├── 📖 Documentation
│   ├── README.md
│   ├── START_HERE.md
│   ├── EXTERNAL_FILES_GUIDE.md
│   ├── PACKAGE_CONTENTS.md
│   ├── PACKAGE_VERIFICATION_FINAL.md
│   └── FOLDER_STRUCTURE.md         ← This file
│
├── 🎹 API
│   ├── api.py
│   ├── api_http.py
│   └── test_api.py
│
├── 🧪 Tests
│   ├── test_piano_pipeline_only.py
│   ├── test_guitar_pipeline_only.py
│   ├── test_bass_pipeline.py
│   ├── test_piano_dynamic_selection.py
│   ├── test_guitar_ir.py
│   └── verify_components.py
│
├── ⚙️ Setup
│   └── requirements.txt
│
├── 📂 Code
│   ├── modules/
│   ├── third_party/
│   └── models/
│
├── 📂 Dependencies
│   └── external/
│
└── 📂 Test Data
    └── test_samples/
```

**Removed**:
- __pycache__/ (auto-recreated)
- test_outputs/ (auto-recreated)
- api_log/ (auto-recreated)
- data/ (if empty)
- PACKAGE_CONTENTS.txt (optional)
- setup_external.py (optional)
- test_examples/ (if unused)

---

## 📊 Size Breakdown

| Component | Size | Keep/Remove |
|-----------|------|-------------|
| Documentation (.md) | ~50 KB | ✅ Keep |
| API files (.py) | ~30 KB | ✅ Keep |
| Test scripts (.py) | ~30 KB | ✅ Keep |
| Setup files | ~10 KB | ✅ Keep (requirements.txt) |
| modules/ | ~2 MB | ✅ Keep |
| third_party/ | ~100 MB | ✅ Keep |
| models/ | ~100 MB | ✅ Keep |
| external/ | ~1.24 GB | ✅ Keep |
| test_samples/ | ~1 MB | ✅ Keep |
| __pycache__/ | varies | ❌ Remove |
| test_outputs/ | varies | ❌ Remove (auto-recreate) |

**Total Essential**: ~1.44 GB
**Total with Caches**: ~1.44+ GB (varies)

---

## 🎯 Summary

### Current State:
- ✅ Well organized
- ⚠️ Some auto-generated folders can be cleaned
- ⚠️ Some duplicate/dev files can be removed

### Recommended Actions:
1. ✅ Keep all .md documentation (5 files)
2. ✅ Keep all .py scripts (9 files)
3. ✅ Keep all code folders (modules/, third_party/, models/, external/)
4. ❌ Remove __pycache__/ (auto-regenerated)
5. ❌ Remove test_outputs/ (auto-regenerated)
6. ⚠️ Optional: Remove PACKAGE_CONTENTS.txt (duplicate)
7. ⚠️ Optional: Remove setup_external.py (dev only)

### After Cleanup:
- Cleaner structure
- Still fully functional
- Easy to tar/distribute

---

**Created**: Dec 2, 2024
**Purpose**: Package structure documentation and cleanup guide

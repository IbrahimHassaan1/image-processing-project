# Model Licence & Weights Review (T006)

Constitution "Constraints & Technology Baseline" requires **every model to pass a licence
review before use**, and any model with a commercial-use restriction **MUST NOT be shipped
without explicit sign-off**. This is the review record. Version/date columns are checked at
each refresh.

> Statuses below are the **starting assessment from research.md R3** and MUST be re-verified
> against each upstream repo's `LICENSE` and the specific checkpoint's terms before any
> production/commercial use. This is not legal advice.

## Super-resolution

| Model | Mode role | Upstream | Licence (verify) | Weights licence | Commercial use | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Real-ESRGAN x4plus | Balanced (default) | github.com/xinntao/Real-ESRGAN | BSD-3 (code) | Apache-2.0/weights — verify pretrained terms | Likely OK, confirm training-data clause | ⬜ Review |
| Real-ESRGAN compact (anime/general) | Fast | Real-ESRGAN repo | BSD-3 | Verify | Confirm | ⬜ Review |
| HAT | Best | github.com/XPixelGroup/HAT | Check repo | Non-commercial? research weights common | **Flag** — verify before ship | ⬜ Review |
| SwinIR | Best (alt) | github.com/JingyunLiang/SwinIR | MIT (code) | Weights research-use — verify | **Flag** | ⬜ Review |
| SUPIR / DiffBIR (Ultra, R3) | Ultra (server, optional) | Fanghua-Yu/SUPIR · niteranx/DiffBIR | Diffusion-based; often non-commercial / SD-derived | **High risk** | **Flag — sign-off required** | ⬜ Review |
| waifu2x / Real-ESRGAN anime | Illustration | nagadomi/waifu2x | MIT | Verify | Confirm | ⬜ Review |

## Face restoration (optional pass)

| Model | Use | Upstream | Licence (verify) | Commercial | Status |
| --- | --- | --- | --- | --- | --- |
| GFPGAN | Face enhance w/ strength | TencentARC/GFPGAN | Apache-2.0 (code) | **Training data / identity terms — verify** | ⬜ Review |
| CodeFormer | Face enhance alt | sczhou/CodeFormer | MIT (code) / s-tuz? **verify checkpoint** | **Flag** | ⬜ Review |

## Detection / segmentation / analysis (smart crop, R2/R3)

| Model | Use | Upstream | Licence (verify) | Commercial | Status |
| --- | --- | --- | --- | --- | --- |
| RetinaFace | Face detect | biubug6/Pytorch_Retinaface | MIT | Confirm | ⬜ Review |
| YuNet | Face detect (OpenCV) | opencv (dnn/face_detection_yunet) | Apache-2.0 | OK | ⬜ Review |
| MTCNN | Face detect alt | ipazc/mtcnn | MIT | OK | ⬜ Review |
| Faster R-CNN / Mask R-CNN | Subject detect/seg | facebookresearch/detectron2 | Apache-2.0 | Weights COCO — verify COCO licence | ⬜ Review |
| YOLO (Ultralytics) | Fast subject detect | ultralytics/ultralytics | **AGPL-3.0** | **⚠️ Copyleft — sign-off / purchase licence required** | ⬜ Blocked pending review |
| SAM (Segment Anything) | Segmentation | facebookresearch/segment-anything | Apache-2.0 (code) | weights Apache/CC — verify | ⬜ Review |
| U²-Net | Saliency | xuebinqin/U-2-Net | **AGPL-3.0** | **⚠️ Copyleft — sign-off required** | ⬜ Blocked pending review |
| LaMa | Smart extend (inpaint) | advimman/lama | MIT (code) | weights verify | ⬜ Review |

## Metrics tooling (evaluation, not shipped inference)

| Tool | Use | Upstream | Licence | Status |
| --- | --- | --- | --- | --- |
| LPIPS | richzhang/PerceptualSimilarity | MIT | ⬜ Review |
| pyiqa (NIQE/MUSIQ/CLIP-IQA) | chaofengc/IQA-PyTorch | Check repo (some sub-models vary) | ⬜ Review |

## Weight handling & provenance rules

1. **Never commit weight binaries** to the repo — download at deploy time into `models/`
   (gitignored) and verify a recorded SHA-256 checksum for reproducibility (Constitution III).
2. Record, per model: exact checkpoint URL, licence text snapshot date, SHA-256, and the
   reviewer sign-off for any non-commercial / copyleft (AGPL) item.
3. **AGPL / non-commercial items block default enablement** until the owner approves either a
   commercial licence purchase or removal (e.g. YOLO, U²-Net, some SUPIR/DiffBIR/HAT/SwinIR
   checkpoints).
4. Prefer permissively-licensed equivalents when a restriction is unacceptable (e.g. YuNet /
   OpenCV DNN for faces; Detectron2 YOLOv-free variants; classical resize always available).

## Sign-off

| Date | Reviewer | Decision | Models covered |
| --- | --- | --- | --- |
| _pending_ | Ibrahim (product owner) | — | — |

**Checkboxes**: ⬜ Review → 🟡 Pending sign-off → ✅ Approved. Update the Status column and this
sign-off table as each upstream licence is confirmed.

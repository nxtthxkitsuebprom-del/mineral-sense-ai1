# AI Color Training – MINERAL SENSE AI

## Camera and fixed-light setup

1. Keep the existing USB camera connected to the computer running `camera_stream_sender.py`.
2. Set `CAMERA_BACKEND_URL` to the Render service base URL and `API_KEY` to the same camera API key configured on Render.
3. Start `camera_stream_sender.py`. It posts JPEG frames to `POST /api/camera/frame`.
4. Open `/ai-training` while signed in. The **capture from USB camera** button saves the latest received frame as a labeled training sample.
5. Use a closed light box, fixed LED current/brightness, fixed camera exposure/white balance, fixed sample container, and a fixed container position. Avoid changing these between sample classes.

## Reference labels

- pH: integer reference pH 1–14. Use prepared pH buffer/standard solutions with known values.
- N, P, K: the existing discrete color scale 0–4. Use the actual reagent kit and standards for each nutrient separately.
- The model does not measure N/P/K directly. It classifies reagent color and must be calibrated against standards and an independent reference method.

## Dataset and training

- At least 5 images per reference class are required to enable a first training run; 20–50 images per class are recommended.
- Capture samples across multiple sessions and, where possible, multiple independently prepared standard solutions. Do not only save consecutive frames of one vial.
- The training page compares Random Forest and SVM using RGB/HSV/LAB features against a small CNN using the central sample ROI.
- The model with the highest macro-F1 score on the held-out image split is selected for each analyte.
- Test the selected model on separately prepared standards that were not used during training. The reported image-split score is not a laboratory accuracy guarantee.

## API

- `POST /api/camera/frame`: camera stream upload; requires `X-API-Key`.
- `POST /api/ai-color/sample`: upload and label one sample; requires a signed-in session.
- `POST /api/ai-color/capture`: save the latest USB camera frame with a label; requires a signed-in session.
- `GET /api/ai-color/dataset`: sample counts and latest report.
- `POST /api/ai-color/train` and `GET /api/ai-color/train/status`: background model comparison.
- `POST /api/ai-color/predict` and `POST /api/ai-color/predict-live`: test an uploaded image or latest camera frame.

Training images and models are stored under `AI_COLOR_DATA_DIR` or, by default, under the directory containing `DB_PATH`. On Render this uses the persistent disk mounted at `/var/data`.

## Integration boundary

Live prediction is currently exposed as a test/verification workflow. It does not overwrite the production pH/N/P/K values automatically. Before automatic use, confirm the physical camera position and central ROI for each tube, validate each analyte with independent standards, and then connect the verified predictions to the Arduino/Nextion cycle state machine. This prevents a frame containing the wrong tube or an uncertain color from being stored as a soil result.

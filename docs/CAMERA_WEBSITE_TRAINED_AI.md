# Website-trained AI inference for the camera

The camera reader calls `POST /api/camera/ai-predict` using the existing `X-API-Key` camera authentication. The endpoint runs `ai_color_training.predict(analyte, image)`, which reads the training report and loads the per-analyte winner (Random Forest or SVM).

## Runtime behavior
- The camera sends the current frame for the Arduino-selected analyte only.
- AI prediction is the primary source of the numeric pH/N/P/K level.
- Existing HSV/RGB ROI checks remain as supporting evidence that a sample is present.
- A missing model, API failure, stale response, or confidence below 0.70 prevents locking a result and therefore prevents Arduino position ACK.
- The existing 3-second stability check and backend-save-before-ACK behavior remain in effect.

## Setup
1. Deploy this branch's `app.py` and `arduino_serial_bridge.py` to the backend.
2. Configure `BACKEND_URL` and the existing `API_KEY` in the local camera environment.
3. Train each analyte on the website before operating the camera. Each analyte needs a trained model covering all its levels.
4. Replace the local camera reader with the updated `camera_reader_rotating_tray_NPK_0-4_Nfix.py` supplied with this patch.

## Safety/testing
No physical camera, Arduino, motor, or live Render deployment test is claimed. First verify the API and AI predictions with the motor disconnected or otherwise mechanically secured.

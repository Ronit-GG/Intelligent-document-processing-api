# Intelligent Document & Language Processing API

A FastAPI-based backend service that accepts PDF or image documents, performs OCR using Tesseract, detects language, translates content to English (if required), extracts structured fields, and generates a confidence-aware processing summary.

---

##  Features

* Document Intake (PDF/Image Upload)
* Tesseract OCR-based Text Extraction
* Language Detection using `langdetect`
* Automatic Translation to English using `deep-translator`
* Structured Field Extraction:

  * Name
  * Date
  * Identifier
  * Address
* Confidence Scoring for OCR & Extracted Fields
* Human-readable Insight Summary
* SQLite Result Storage
* RESTful API Endpoints

---

##  Tech Stack

* **Backend Framework:** FastAPI
* **OCR Engine:** Tesseract OCR
* **PDF Processing:** PyMuPDF
* **Image Processing:** Pillow
* **Language Detection:** Langdetect
* **Translation:** Deep Translator
* **Database:** SQLite

---

##  Project Structure

```
app/
├── main.py
├── database.py
├── ocr.py
├── language.py
├── extractor.py
├── summary.py
├── schemas.py
```

---

##  API Endpoints

| Method | Endpoint               | Description                          |
| ------ | ---------------------- | ------------------------------------ |
| POST   | `/process-document`    | Upload document for OCR & extraction |
| GET    | `/result/{request_id}` | Retrieve full processed result       |
| GET    | `/health`              | Service health check                 |

---

##  Processing Pipeline

1. Upload Document (PDF/Image)
2. OCR Text Extraction (Tesseract)
3. Language Detection
4. Translation (if required)
5. Structured Field Extraction
6. Confidence Scoring
7. Summary Generation
8. Store Result in SQLite DB
9. Retrieve using `request_id`

---

##  Sample Test Results

###  ICSE Class 10 Marksheet

* OCR Confidence: ~85%
* Identifier extracted successfully
* Language detected: English

###  Voter ID Card

* Name extracted successfully
* Identifier detected
* Structured summary generated

> **Note:** OCR performance may degrade for laminated ID cards (e.g., Aadhaar) due to low contrast and background noise without preprocessing.

---

## ▶ How to Run Locally

### 1. Install Dependencies

```
pip install fastapi uvicorn pytesseract pillow pymupdf langdetect deep-translator python-multipart
```

### 2. Run the Server

```
uvicorn app.main:app --reload
```

### 3. Open Swagger UI

```
http://127.0.0.1:8000/docs
```

---

##  Screenshots

### Swagger Home Page : 
![Home](Screenshots/SwaggerHomePage.png)

### POST process-document Working :
![Post](Screenshots/POST_process-document_Working.png)

### GET result{request_id} Output :
![Get](Screenshots/GET_result{request_id}_Output.png)

---

##  Author

**Ronit Singh**
B.Tech Computer Science & Engineering
Techno India University


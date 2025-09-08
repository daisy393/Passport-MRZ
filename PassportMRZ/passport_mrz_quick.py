import os
import re
import cv2
import pytesseract
from PIL import Image
from datetime import datetime


pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

IMAGE_PATH = r"assets\passport.jpg"
print("Exists?", os.path.exists(IMAGE_PATH))

ALLOWED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<")


def crop_mrz(image):
    h, w = image.shape[:2]
    y1 = int(h * 0.72)  
    return image[y1:h, 0:w]


def ocr_mrz(mrz_bgr):
    g = cv2.cvtColor(mrz_bgr, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    g = cv2.bilateralFilter(g, 7, 50, 50)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 31, 10)

    cfg = r'--oem 1 --psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<'
    raw = pytesseract.image_to_string(Image.fromarray(bw), lang='eng', config=cfg)

   
    text = raw.upper().replace(" ", "")
    text = "".join(ch for ch in text if ch in ALLOWED or ch == "\n")
    lines = [ln for ln in text.splitlines() if len(ln) >= 30]

    
    lines = sorted(lines, key=len, reverse=True)[:2]

    
    lines = [(ln + "<" * 44)[:44] for ln in lines]
    return lines, bw


# MRZ parsing
 
def mrz_char_value(c):
    if c == "<":
        return 0
    if "0" <= c <= "9":
        return ord(c) - ord("0")
    if "A" <= c <= "Z":
        return ord(c) - ord("A") + 10
    return 0


def check_digit(field, cd):
    weights = [7, 3, 1]
    total = 0
    for i, ch in enumerate(field):
        total += mrz_char_value(ch) * weights[i % 3]
    return str(total % 10) == cd


def parse_td3(line1, line2):

    line1 = (line1 + "<" * 44)[:44]
    line2 = (line2 + "<" * 44)[:44]


    if not line1.startswith("P<") and line2.startswith("P<"):
        line1, line2 = line2, line1

    # --- Line 1 ---
    doc_type = line1[0:2]               
    issuing_state = line1[2:5]          
    names_field = line1[5:44]           

    # Names
    parts = names_field.split("<<", 2)
    surname_raw = parts[0]
    given_raw = parts[1] if len(parts) > 1 else ""

    def clean_name(x):
        x = x.replace("<", " ").strip()
        x = re.sub(r"\s+", " ", x)
        return x

    surname = clean_name(surname_raw).title()
    given_names = clean_name(given_raw).title()

    # --- Line 2 ---
    passport_number = line2[0:9]
    pn_cd = line2[9]
    nationality = line2[10:13]
    birth_date = line2[13:19]   
    bd_cd = line2[19]
    sex = line2[20]             
    expiry_date = line2[21:27]  
    ed_cd = line2[27]
    personal_no = line2[28:42]
    personal_cd = line2[42]
    composite_cd = line2[43]

   
    passport_number = passport_number.replace("O", "0").replace("I", "1")
    birth_date = birth_date.replace("O", "0").replace("I", "1")
    expiry_date = expiry_date.replace("O", "0").replace("I", "1")

    
    valid_pn = check_digit(passport_number, pn_cd)
    valid_bd = check_digit(birth_date, bd_cd)
    valid_ed = check_digit(expiry_date, ed_cd)
    valid_pers = check_digit(personal_no, personal_cd)

    
    composite_field = passport_number + pn_cd + birth_date + bd_cd + expiry_date + ed_cd + personal_no + personal_cd
    valid_composite = check_digit(composite_field, composite_cd)

   
    def fmt_date(yymmdd):
        if not re.fullmatch(r"\d{6}", yymmdd):
            return ""
        yy = int(yymmdd[0:2]); mm = int(yymmdd[2:4]); dd = int(yymmdd[4:6])
        
        current_year = datetime.utcnow().year % 100
        century = 2000 if yy <= current_year else 1900
        try:
            return datetime(century + yy, mm, dd).strftime("%Y-%m-%d")
        except ValueError:
            return ""

    birth_fmt = fmt_date(birth_date)
    expiry_fmt = fmt_date(expiry_date)
    return { 
        "document_type":   doc_type,
        "issuing_country": issuing_state,
        "surname":         surname,
        "given_names":     given_names,
        "passport_number": passport_number,
        "nationality":     nationality,
        "sex":             sex if sex in "MF" else "Unspecified",
        "birth_date":      birth_fmt,
        "expiry_date":     expiry_fmt,
        "valid_number":    valid_pn,
        "valid_birth":     valid_bd,
        "valid_expiry":    valid_ed,
        "valid_personal":  valid_pers,
        "valid_composite": valid_composite,
    }


# main 
if __name__ == "__main__":
    img = cv2.imread(IMAGE_PATH)
    if img is None:
        raise SystemExit("Image not found!")

    mrz_img = crop_mrz(img)
    lines, bw = ocr_mrz(mrz_img)

    if len(lines) < 2:
        print("❌ Could not find two MRZ lines. Try a clearer/better-cropped image.")
    else:
        l1, l2 = lines[0], lines[1]
        fields = parse_td3(l1, l2)

        
      
        print("\n")
        print(f"Name: {fields['given_names']} {fields['surname']}".strip())
        print(f"Date of birth: {fields['birth_date']}  (valid: {fields['valid_birth']})")
        print(f"Sex: {fields['sex']}")
        print(f"Passport number: {fields['passport_number']}  (valid: {fields['valid_number']})")
        print(f"Issuing country: {fields['issuing_country']}    Nationality: {fields['nationality']}")
        print(f"Expiry date: {fields['expiry_date']}  (valid: {fields['valid_expiry']})")
        print(f"Composite checksum valid: {fields['valid_composite']}")

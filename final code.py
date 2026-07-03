# serial_bill_to_pdf_with_ack_improved.py
import serial
import time
import os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import traceback

# -------- CONFIG ----------
COM_PORT = "COM4"          # change if required
BAUDRATE = 9600
OUTPUT_DIR = r"D:\Bills"   # change if required
SAVE_RAW = True            # also save raw .txt for debugging
RECONNECT_DELAY = 3        # seconds before trying to reopen serial on failure
VERBOSE = True
# --------------------------

# ---------- PRICE OVERRIDES ----------
# Force these unit prices (Rs) for matching product names
OVERRIDE_PRICES = {
    "rice": 60.0,
    "sugar": 40.0,
    "wheat": 35.0,
    "oil": 120.0,
    "salt": 22.0,
    "tea": 200.0,
    "milk": 50.0,
    "biscuits": 25.0,
}
# -------------------------------------

if not os.path.exists(OUTPUT_DIR):
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
    except Exception as e:
        print("Failed to create output dir:", OUTPUT_DIR, e)
        raise

def log(*args, **kwargs):
    if VERBOSE:
        print(*args, **kwargs)

def generate_pdf_from_parsed(items, scanned_names, total_items, total_amount):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname_pdf = os.path.join(OUTPUT_DIR, f"bill_{ts}.pdf")
    try:
        c = canvas.Canvas(fname_pdf, pagesize=A4)
        width, height = A4
        x = 40
        y = height - 60

        # ---------- TITLE (Store Name) ----------
        title = "BRO'S MART"
        c.setFont("Helvetica-Bold", 20)
        title_w = c.stringWidth(title, "Helvetica-Bold", 20)
        c.drawString((width - title_w) / 2.0, y, title)
        y -= 34

        # ---------- BILL SUMMARY HEADER ----------
        c.setFont("Helvetica-Bold", 16)
        c.drawString(x, y, "BILL SUMMARY")
        y -= 28
        c.setFont("Helvetica", 11)
        c.drawString(x, y, f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        y -= 22

        # ---------- ITEMS LIST ----------
        c.setFont("Helvetica-Bold", 12)
        c.drawString(x, y, "Items")
        y -= 20
        c.setFont("Helvetica", 11)

        if not items:
            c.drawString(x, y, "No items")
            y -= 18
        else:
            for it in items:
                # show "kg" after qty for sugar/rice items
                name_lower = it['name'].strip().lower()
                qty_display = f"{it['qty']}"  # default
                if "sugar" in name_lower or "rice" in name_lower:
                    qty_display = f"{it['qty']} kg"

                line = f"{it['name']}: {qty_display} x Rs {it['unit']:.2f} = Rs {it['line']:.2f}"
                c.drawString(x, y, line)
                y -= 18

                # ---------- PAGE BREAK HANDLING ----------
                if y < 120:
                    c.showPage()
                    y = height - 60

                    # Redraw header on new page
                    c.setFont("Helvetica-Bold", 20)
                    title_w = c.stringWidth(title, "Helvetica-Bold", 20)
                    c.drawString((width - title_w) / 2.0, y, title)
                    y -= 34

                    c.setFont("Helvetica-Bold", 16)
                    c.drawString(x, y, "BILL SUMMARY")
                    y -= 28

                    c.setFont("Helvetica", 11)

        # ---------- TOTALS SECTION ----------
        y -= 6
        c.setFont("Helvetica-Bold", 11)
        c.drawString(x, y, f"Scanned items: {scanned_names}")
        y -= 18
        c.drawString(x, y, f"Total Items: {total_items}")
        y -= 18
        c.drawString(x, y, f"Total Amount: Rs {total_amount:.2f}")

        # ---------- THANK YOU & QUOTE ----------
        y -= 40
        thank_text = "Thank you! Visit Again."
        c.setFont("Helvetica-Bold", 14)
        thank_w = c.stringWidth(thank_text, "Helvetica-Bold", 14)
        c.drawString((width - thank_w) / 2.0, y, thank_text)  # centered

        y -= 24
        c.setFont("Helvetica-Oblique", 11)
        c.drawString(x, y, '')

        # Save PDF
        c.showPage()
        c.save()
        return fname_pdf

    except Exception:
        log("Error generating PDF:", traceback.format_exc())
        raise


def parse_and_generate(lines):
    items = []
    scanned_names = ""
    total_items = 0
    total_amount = 0.0

    # Parse incoming lines into items (expected format: name|qty|unit|line)
    for i, ln in enumerate(lines, start=1):
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith("TOTAL_ITEMS|"):
            try:
                total_items = int(ln.split("|",1)[1])
            except Exception:
                log(f"[parse warning] TOTAL_ITEMS parse fail on line {i}: {ln}")
        elif ln.startswith("TOTAL_AMOUNT|"):
            try:
                total_amount = float(ln.split("|",1)[1])
            except Exception:
                log(f"[parse warning] TOTAL_AMOUNT parse fail on line {i}: {ln}")
        elif ln.startswith("SCANNED_NAMES|"):
            scanned_names = ln.split("|",1)[1]
        else:
            parts = ln.split("|")
            if len(parts) == 4:
                try:
                    name = parts[0].strip()
                    qty = int(parts[1])
                    unit = float(parts[2])
                    line_total = float(parts[3])
                    items.append({'name': name, 'qty': qty, 'unit': unit, 'line': line_total})
                except Exception:
                    log(f"[parse warning] item parse fail on line {i}: {ln}")
            else:
                log(f"[parse info] Unrecognized line format (ignored) line {i}: {ln}")

    # ---------- Apply overrides for sugar and rice, recompute line totals ----------
    recomputed_total = 0.0
    recomputed_count = 0
    for it in items:
        nm = it['name'].strip().lower()
        overridden = False
        if "sugar" in nm:
            it['unit'] = OVERRIDE_PRICES.get("sugar", it['unit'])
            overridden = True
        elif "rice" in nm:
            it['unit'] = OVERRIDE_PRICES.get("rice", it['unit'])
            overridden = True
        elif "wheat" in nm:
            it['unit'] = OVERRIDE_PRICES.get("wheat", it['unit'])
            overridden = True
        elif "oil" in nm:
            it['unit'] = OVERRIDE_PRICES.get("oil", it['unit'])
            overridden = True
        elif "salt" in nm:
            it['unit'] = OVERRIDE_PRICES.get("salt", it['unit'])
            overridden = True
        elif "tea" in nm:
            it['unit'] = OVERRIDE_PRICES.get("tea", it['unit'])
            overridden = True
        elif "milk" in nm:
            it['unit'] = OVERRIDE_PRICES.get("milk", it['unit'])
            overridden = True
        elif "biscuits" in nm:
            it['unit'] = OVERRIDE_PRICES.get("biscuits", it['unit'])
            overridden = True

        # Recompute line total using possibly overridden unit
        try:
            it['line'] = float(it['qty']) * float(it['unit'])
        except Exception:
            # fallback to existing line value if multiplication fails
            try:
                it['line'] = float(it.get('line', 0.0))
            except:
                it['line'] = 0.0

        recomputed_total += it['line']
        try:
            recomputed_count += int(it.get('qty', 0))
        except:
            pass

        if overridden:
            log(f"[override] Applied price override for '{it['name']}', unit set to Rs {it['unit']:.2f}")

    # Overwrite totals with recomputed values so PDF reflects overrides
    total_amount = recomputed_total
    total_items = recomputed_count

    # Optionally save raw text (original input) for debugging
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_path = os.path.join(OUTPUT_DIR, f"bill_{ts}.txt")
    if SAVE_RAW:
        try:
            with open(raw_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            log("Saved raw text:", raw_path)
        except Exception as e:
            log("Failed to save raw text:", e)

    pdf_path = generate_pdf_from_parsed(items, scanned_names, total_items, total_amount)
    log("Saved PDF:", pdf_path)
    return pdf_path


def open_serial():
    try:
        ser = serial.Serial(COM_PORT, BAUDRATE, timeout=1)
        log(f"Opened serial {COM_PORT} at {BAUDRATE} baud")
        time.sleep(0.5)
        return ser
    except Exception as e:
        log("Failed to open serial port:", e)
        return None


def main():
    ser = open_serial()
    while ser is None:
        log(f"Retrying open in {RECONNECT_DELAY}s...")
        time.sleep(RECONNECT_DELAY)
        ser = open_serial()

    collecting = False
    buffer = []
    try:
        while True:
            try:
                raw = ser.readline()
            except Exception as e:
                log("Serial read error:", e)
                try:
                    ser.close()
                except:
                    pass
                ser = None
                while ser is None:
                    log("Attempting reconnect...")
                    ser = open_serial()
                    time.sleep(RECONNECT_DELAY)
                continue

            if not raw:
                time.sleep(0.02)
                continue

            try:
                line = raw.decode('utf-8', errors='ignore').strip()
            except Exception:
                # fallback decode (shouldn't normally happen)
                line = raw.decode(errors='ignore').strip()

            if not line:
                continue

            log("<<", line)

            if line == "BILL_START":
                collecting = True
                buffer = []
                log("Collection started")
                continue

            if line == "BILL_END" and collecting:
                try:
                    pdf_path = parse_and_generate(buffer)
                except Exception as e:
                    log("Failed to parse/generate PDF:", e)
                    pdf_path = None

                collecting = False
                buffer = []

                ack_filename = os.path.basename(pdf_path) if pdf_path else "ERROR"
                ack = f"PDF_SAVED|{ack_filename}\r\n"
                try:
                    ser.write(ack.encode('utf-8'))
                    log(">> Sent ACK:", ack.strip())
                except Exception as e:
                    log("Failed to send ACK:", e)
                continue

            if collecting:
                buffer.append(line)

    except KeyboardInterrupt:
        log("Exiting by user")
    finally:
        try:
            ser.close()
        except:
            pass


if __name__ == "__main__":
    main()

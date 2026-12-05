// Field photos: read the capture time and GPS from the camera's EXIF data
// (before it is thrown away), then re-encode as a JPEG at most 1600 px wide or
// tall. Drawing to a canvas drops all EXIF, so the photo that leaves the phone
// carries no hidden location; capture time and GPS travel as separate fields.
import type { Photo } from "./logic";

export const MAX_PX = 1600;

type Exif = { takenAt: string | null; lat: number | null; lon: number | null };

/** Minimal EXIF reader: DateTimeOriginal and GPS from a JPEG. Never throws. */
export function readExif(buf: ArrayBuffer): Exif {
  const none: Exif = { takenAt: null, lat: null, lon: null };
  try {
    const v = new DataView(buf);
    if (v.getUint16(0) !== 0xffd8) return none;
    let off = 2;
    while (off + 4 < v.byteLength) {
      const marker = v.getUint16(off);
      const size = v.getUint16(off + 2);
      if (marker === 0xffe1 && v.getUint32(off + 4) === 0x45786966) return parseTiff(v, off + 10);   // "Exif"
      if ((marker & 0xff00) !== 0xff00) break;
      off += 2 + size;
    }
  } catch { /* not a readable JPEG: no EXIF */ }
  return none;
}

function parseTiff(v: DataView, start: number): Exif {
  const le = v.getUint16(start) === 0x4949;
  const u16 = (o: number) => v.getUint16(start + o, le);
  const u32 = (o: number) => v.getUint32(start + o, le);
  const ifd = (o: number) => {
    const n = u16(o), tags = new Map<number, { type: number; count: number; valueOff: number }>();
    for (let i = 0; i < n; i++) {
      const e = o + 2 + i * 12;
      tags.set(u16(e), { type: u16(e + 2), count: u32(e + 4), valueOff: e + 8 });
    }
    return tags;
  };
  const ascii = (t: { count: number; valueOff: number }) => {
    const p = t.count > 4 ? u32(t.valueOff) : t.valueOff;
    let s = "";
    for (let i = 0; i < t.count - 1; i++) s += String.fromCharCode(v.getUint8(start + p + i));
    return s;
  };
  const rationals = (t: { count: number; valueOff: number }) => {
    const p = u32(t.valueOff);
    return Array.from({ length: t.count }, (_, i) => u32(p + i * 8) / (u32(p + i * 8 + 4) || 1));
  };
  const out: Exif = { takenAt: null, lat: null, lon: null };
  const ifd0 = ifd(u32(4));
  const exifPtr = ifd0.get(0x8769), gpsPtr = ifd0.get(0x8825);
  if (exifPtr) {
    const dt = ifd(u32(exifPtr.valueOff)).get(0x9003);           // DateTimeOriginal "YYYY:MM:DD HH:MM:SS"
    if (dt) {
      const m = ascii(dt).match(/^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})/);
      if (m) out.takenAt = `${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6]}+05:30`;   // camera clocks in India: IST
    }
  }
  if (gpsPtr) {
    const g = ifd(u32(gpsPtr.valueOff));
    const latRef = g.get(1), lat = g.get(2), lonRef = g.get(3), lon = g.get(4);
    if (lat && lon) {
      const dms = (a: number[]) => a[0] + a[1] / 60 + a[2] / 3600;
      out.lat = dms(rationals(lat)) * (latRef && ascii({ ...latRef, count: 2 }) === "S" ? -1 : 1);
      out.lon = dms(rationals(lon)) * (lonRef && ascii({ ...lonRef, count: 2 }) === "W" ? -1 : 1);
    }
  }
  return out;
}

/** Resize to at most MAX_PX, JPEG 0.82, as base64. EXIF is gone after this. */
export async function preparePhoto(file: File, fromCamera: boolean): Promise<Photo> {
  const buf = await file.arrayBuffer();
  const exif = readExif(buf);
  const takenAt = exif.takenAt ?? (fromCamera ? new Date(file.lastModified).toISOString() : null);
  let bitmap: ImageBitmap | HTMLImageElement;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    bitmap = await new Promise<HTMLImageElement>((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = reject;
      img.src = URL.createObjectURL(file);
    });
  }
  const w0 = "naturalWidth" in bitmap ? bitmap.naturalWidth : bitmap.width;
  const h0 = "naturalHeight" in bitmap ? bitmap.naturalHeight : bitmap.height;
  const k = Math.min(1, MAX_PX / Math.max(w0, h0));
  const w = Math.round(w0 * k), h = Math.round(h0 * k);
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  canvas.getContext("2d")!.drawImage(bitmap, 0, 0, w, h);
  const blob = await new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("could not encode the photo"))), "image/jpeg", 0.82));
  const b64 = await new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",", 2)[1]);
    r.onerror = () => reject(r.error);
    r.readAsDataURL(blob);
  });
  return { b64, takenAt, lat: exif.lat, lon: exif.lon, width: w, height: h };
}

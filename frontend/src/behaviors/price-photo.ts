import { t } from "../messages.ts";

/** Choosing a photo is enough: it is made smaller on this device and sent to be read. */
const LONGEST_EDGE = 2048;
const SMALL_ENOUGH = 1_200_000;

/** The size a photo is sent at. A photo that already fits keeps its size. */
export function fittedSize(width: number, height: number): { width: number; height: number } {
  const scale = Math.min(1, LONGEST_EDGE / Math.max(width, height));
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

/** A lighter copy for a slow connection abroad, or the same file when that cannot be made. */
async function lighterCopy(file: File): Promise<File> {
  if (file.size <= SMALL_ENOUGH) return file;
  try {
    const picture = await createImageBitmap(file);
    const size = fittedSize(picture.width, picture.height);
    const canvas = document.createElement("canvas");
    canvas.width = size.width;
    canvas.height = size.height;
    canvas.getContext("2d")?.drawImage(picture, 0, 0, size.width, size.height);
    picture.close();
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.88),
    );
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], "price.jpg", { type: "image/jpeg" });
  } catch {
    return file;
  }
}

export function enhancePricePhotos(): void {
  for (const form of document.querySelectorAll<HTMLFormElement>("form[data-price-photo]")) {
    if (form.dataset.ready !== undefined) continue;
    const input = form.querySelector<HTMLInputElement>("input[type=file]");
    const label = form.querySelector<HTMLElement>("[data-price-photo-label]");
    const send = form.querySelector<HTMLButtonElement>("[data-price-photo-send]");
    if (!input || !label) continue;
    form.dataset.ready = "";
    if (send) send.hidden = true;
    const invitation = label.textContent;

    input.addEventListener("change", async () => {
      const file = input.files?.[0];
      if (!file || form.getAttribute("aria-busy") === "true") return;
      form.setAttribute("aria-busy", "true");
      label.setAttribute("role", "status");
      label.textContent = t("Reading the price…");
      const copy = await lighterCopy(file);
      if (copy !== file) {
        const transfer = new DataTransfer();
        transfer.items.add(copy);
        input.files = transfer.files;
      }
      form.submit();
    });
    // Back restores this page as it was left, in the middle of reading.
    window.addEventListener("pageshow", (event) => {
      if (!event.persisted) return;
      form.removeAttribute("aria-busy");
      label.textContent = invitation;
      input.value = "";
    });
  }
}

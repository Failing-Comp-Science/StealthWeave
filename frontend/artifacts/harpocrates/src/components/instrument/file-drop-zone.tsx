import { useRef, useState, type ChangeEvent, type DragEvent, type ReactNode, type RefObject } from "react";
import { AudioLines, Check, FileImage, FileText, Upload, X } from "lucide-react";
import { formatBytes } from "@/lib/format";
import { classifyFile, type Modality } from "@/lib/file-classify";
import { sniffImageDimensions } from "@/lib/image-dimensions";

export type DropFileKind = Modality;

export interface DropFile {
  file: File;
  url: string;
  kind: DropFileKind;
  /** Concrete format token from magic-byte sniffing, e.g. "png" | "jpeg". */
  format?: string;
  width?: number;
  height?: number;
}

const KIND_ACCEPT: Record<DropFileKind, string> = {
  image: "image/png,image/jpeg,image/webp,image/bmp,image/gif,.png,.jpg,.jpeg,.webp,.bmp,.gif",
  audio: "audio/wav,audio/wave,audio/x-wav,.wav",
  text: "text/plain,text/markdown,text/html,application/json,text/csv,.txt,.md,.html,.json,.csv,.log",
};

const KIND_BADGES: Record<DropFileKind, string[]> = {
  image: ["PNG", "JPG", "WEBP", "BMP"],
  audio: ["WAV"],
  text: ["TXT", "MD", "HTML"],
};

const KIND_ICON: Record<DropFileKind, ReactNode> = {
  image: <FileImage size={16} />,
  audio: <AudioLines size={16} />,
  text: <FileText size={16} />,
};

async function buildDropFile(file: File, kind: DropFileKind, format?: string): Promise<DropFile> {
  const url = URL.createObjectURL(file);
  const base: DropFile = { file, url, kind, format };
  if (kind === "image") {
    // Phase 1: sniff dimensions from the header bytes (instant) instead of a
    // full ``new Image()`` pixel decode. Returns null dims for exotic formats
    // — the preview still works, only the dimension readout is omitted.
    const head = new Uint8Array(await file.slice(0, 65536).arrayBuffer().catch(() => new ArrayBuffer(0)));
    const dims = sniffImageDimensions(format ?? "", head);
    if (dims) return { ...base, ...dims };
    try {
      const bitmap = await createImageBitmap(file);
      const width = bitmap.width;
      const height = bitmap.height;
      bitmap.close();
      return width > 0 && height > 0 ? { ...base, width, height } : base;
    } catch {
      return base;
    }
  }
  return Promise.resolve(base);
}

function previewMeta(selected: DropFile) {
  if (selected.kind === "image") return selected.width && selected.height ? `${selected.width} × ${selected.height}` : "IMAGE READY";
  if (selected.kind === "audio") return "WAV";
  return "TEXT FILE";
}

function FilePreview({
  selected,
  onClear,
  onReplace,
  inputRef,
  onSelect,
  accept,
  testIdPrefix,
  inputTestId,
  previewTestId,
}: {
  selected: DropFile;
  onClear: () => void;
  onReplace: () => void;
  inputRef: RefObject<HTMLInputElement | null>;
  onSelect: (file: File, resetInput: () => void) => void;
  accept: string;
  testIdPrefix: string;
  inputTestId: string;
  previewTestId: string;
}) {
  return (
    <div className={`selected-image${selected.kind === "text" || selected.kind === "audio" ? " no-media" : ""}`} data-testid={previewTestId}>
      {selected.kind === "image" && (
        <div className="preview-image-wrap">
          <img src={selected.url} alt="Selected file" />
          <div className="image-overlay"><Check size={20} /></div>
        </div>
      )}
      <div className="file-details">
        <div className="file-name">{KIND_ICON[selected.kind]}<strong>{selected.file.name}</strong></div>
        <div className="file-meta">{formatBytes(selected.file.size)} <span>·</span> {previewMeta(selected)}</div>
        <div className="file-actions">
          <button onClick={onReplace} aria-label={`Replace ${selected.file.name}`} data-testid={`button-replace-${testIdPrefix}`}>Replace</button>
          <button onClick={onClear} aria-label={`Remove ${selected.file.name}`} className="remove-link" data-testid={`button-remove-${testIdPrefix}`}><X size={13} /> Remove</button>
        </div>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        onChange={(event) => {
          const el = event.target;
          if (el.files?.[0]) onSelect(el.files[0], () => { el.value = ""; });
        }}
        hidden
        data-testid={inputTestId}
      />
    </div>
  );
}

interface FileDropZoneProps {
  selected: DropFile | null;
  onSelect: (file: DropFile) => void;
  onClear: () => void;
  /** Called with a user-facing reason when a dropped file is rejected. */
  onReject?: (reason: string) => void;
  headline: string;
  subline: string;
  cta: string;
  hint?: string;
  formats?: string[];
  kinds?: DropFileKind[];
  testIdPrefix: string;
  stepNumber?: string;
  inputTestId?: string;
  previewTestId?: string;
}

function FileDropZone({
  selected,
  onSelect,
  onClear,
  onReject,
  headline,
  subline,
  cta,
  hint = "or click to browse from your device",
  formats,
  kinds = ["image"],
  testIdPrefix,
  stepNumber = "01",
  inputTestId,
  previewTestId,
}: FileDropZoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [uploadPercent, setUploadPercent] = useState(0);
  const accept = kinds.map((kind) => KIND_ACCEPT[kind]).join(",");
  const badges = formats ?? kinds.flatMap((kind) => KIND_BADGES[kind]);
  const resolvedInputTestId = inputTestId ?? `input-file-${testIdPrefix}`;
  const resolvedPreviewTestId = previewTestId ?? `preview-file-${testIdPrefix}`;

  /**
   * Classify + accept a picked file. Uses magic-byte sniffing (not just MIME),
   * surfaces a visible reason on rejection instead of silently ignoring the
   * file, and ALWAYS clears the input value afterwards so re-selecting the same
   * file (e.g. after a failed encode) fires a fresh change event.
   */
  const process = (file: File | undefined, resetInput?: () => void) => {
    if (!file) {
      resetInput?.();
      return;
    }
    setProcessing(true);
    setUploadPercent(20);
    const progressTimer = setInterval(() => {
      setUploadPercent((prev) => (prev < 85 ? prev + 15 : prev));
    }, 120);

    void classifyFile(file, kinds)
      .then(async (res) => {
        setUploadPercent(75);
        if (res.ok && res.modality) {
          const dropFile = await buildDropFile(file, res.modality, res.format);
          setUploadPercent(100);
          onSelect(dropFile);
        } else {
          onReject?.(res.reason ?? "Unsupported file.");
        }
      })
      .catch(() => onReject?.("Could not read that file."))
      .finally(() => {
        clearInterval(progressTimer);
        setProcessing(false);
        setUploadPercent(0);
        resetInput?.();
      });
  };

  const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
    const el = event.target;
    process(el.files?.[0], () => { el.value = ""; });
  };
  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    process(event.dataTransfer.files?.[0]);
  };
  const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (!processing) inputRef.current?.click();
    }
  };

  return (
    <div className="upload-module">
      <div className="step-heading">
        <span className="step-number">{stepNumber}</span>
        <div>
          <h2>{headline}</h2>
          <p>{subline}</p>
        </div>
      </div>
      {!selected ? (
        <div
          className={dragging ? "drop-zone dragging" : processing ? "drop-zone processing" : "drop-zone"}
          role="button"
          tabIndex={0}
          aria-label={`${headline}: ${cta}. ${subline}. Click or press Enter to choose file.`}
          aria-busy={processing}
          onClick={() => !processing && inputRef.current?.click()}
          onKeyDown={handleKeyDown}
          onDragOver={(event) => { event.preventDefault(); if (!processing) setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          data-testid={`dropzone-${testIdPrefix}`}
        >
          <input ref={inputRef} type="file" accept={accept} onChange={handleChange} hidden data-testid={resolvedInputTestId} />
          {processing ? (
            <div className="drop-processing-state" role="status" aria-live="polite">
              <div className="button-loader drop-loader" />
              <strong>Reading & verifying carrier…</strong>
              <span>Sniffing headers & dimensions ({uploadPercent}%)</span>
              <div className="drop-progress-track">
                <div className="drop-progress-fill" style={{ width: `${uploadPercent}%` }} />
              </div>
            </div>
          ) : (
            <>
              <span className="drop-icon"><Upload size={22} strokeWidth={1.3} /></span>
              <strong>{cta}</strong>
              <span>{hint}</span>
              <div className="format-badges">{badges.map((format) => <b key={format}>{format}</b>)}</div>
            </>
          )}
        </div>
      ) : (
        <FilePreview
          selected={selected}
          onClear={onClear}
          onReplace={() => inputRef.current?.click()}
          inputRef={inputRef}
          onSelect={(file, reset) => process(file, reset)}
          accept={accept}
          testIdPrefix={testIdPrefix}
          inputTestId={resolvedInputTestId}
          previewTestId={resolvedPreviewTestId}
        />
      )}
    </div>
  );
}

export { FileDropZone, type FileDropZoneProps };

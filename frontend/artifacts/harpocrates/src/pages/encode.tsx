import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight, Check, Download, FileImage, FileText,
  LockKeyhole, MessageSquareLock, Plus, RotateCw, ShieldCheck, TriangleAlert, X,
} from "lucide-react";
import { FileDropZone, type DropFile } from "@/components/instrument/file-drop-zone";
import { PasswordInput } from "@/components/instrument/password-input";
import { ToolHeader, EmptyResult, TechnicalDetails } from "@/components/instrument/tool-chrome";
import { Progress } from "@/components/ui/progress";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "@/hooks/use-toast";
import { formatBytes } from "@/lib/format";
import { DEFAULT_UNIFIED_PRESET, getEngineModeLabel, getUnifiedPresetLabel, getPayloadTypeLabel, remainingCapacityBytes, UNIFIED_PRESETS, unifiedPresetToTierId } from "@/lib/encode-decode-mock";
import type { CompressionPreset, EmbedProgress, EmbedResult, PayloadType, UnifiedPresetId } from "@/lib/encode-decode-mock";
import { analyzeCover, CapacityError, payloadTypesFor } from "@/lib/capacity-api";
import { runEmbed, StegoApiError, type EncodeResult as StegoEncodeResult } from "@/lib/stego-api";
import { formatStegoError } from "@/lib/error-messages";

const MAX_MESSAGE = 4000;

const PAYLOAD_ICON: Record<PayloadType, typeof MessageSquareLock> = {
  text: MessageSquareLock,
  "text-file": FileText,
  image: FileImage,
};

const PAYLOAD_HINT: Record<PayloadType, string> = {
  text: "A short secret typed straight into the instrument.",
  "text-file": "A .txt / .md / .html / .json / .csv document — including the educational warning page.",
  image: "A cover-of-a-cover. Prefer a JPEG or small PNG payload — a same-size PNG often will not fit.",
};

export default function EncodePage() {
  const [cover, setCover] = useState<DropFile | null>(null);
  const [analysis, setAnalysis] = useState<{ presets: CompressionPreset[]; payloadTypes: PayloadType[] } | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [payloadType, setPayloadType] = useState<PayloadType | null>(null);
  const [message, setMessage] = useState("");
  const [payloadFile, setPayloadFile] = useState<DropFile | null>(null);
  const [password, setPassword] = useState("");
  const [phase, setPhase] = useState<EmbedProgress["stage"]>("idle");
  const [progress, setProgress] = useState<EmbedProgress | null>(null);
  const [result, setResult] = useState<StegoEncodeResult | null>(null);
  const [error, setError] = useState("");
  const [errorTitle, setErrorTitle] = useState("");
  const [errorHint, setErrorHint] = useState("");
  const [canRetry, setCanRetry] = useState(false);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const analyzeId = useRef(0);
  const analyzeAbort = useRef<AbortController | null>(null);
  const encodeId = useRef(0);
  const encodeAbort = useRef<AbortController | null>(null);
  // Latest object URLs, tracked so an unmount can revoke them without stale closures.
  const urlsRef = useRef<{ cover?: string; payload?: string }>({});
  urlsRef.current = { cover: cover?.url, payload: payloadFile?.url };

  // Abort any in-flight encode and revoke object URLs when the page unmounts.
  useEffect(() => {
    return () => {
      encodeAbort.current?.abort();
      if (urlsRef.current.cover) URL.revokeObjectURL(urlsRef.current.cover);
      if (urlsRef.current.payload) URL.revokeObjectURL(urlsRef.current.payload);
    };
  }, []);

  // --- Cover selection → capacity (raster images client-side) ---
  const selectCover = (file: DropFile) => {
    // A new cover invalidates any in-flight encode + capacity probe and all
    // prior results.
    encodeAbort.current?.abort();
    analyzeAbort.current?.abort();
    encodeId.current += 1;
    setCover((prev) => { if (prev) URL.revokeObjectURL(prev.url); return file; });
    setAnalysis(null);
    // Payload options are derived client-side from the cover modality (Phase 1):
    // step 02 renders immediately instead of waiting on the capacity endpoint.
    const options = payloadTypesFor(file.kind);
    setPayloadType(options[0] ?? "text");
    setPayloadFile((prev) => { if (prev) URL.revokeObjectURL(prev.url); return null; });
    setResult(null);
    setPhase("idle");
    setProgress(null);
    setError("");
    setErrorTitle("");
    setErrorHint("");
    setCanRetry(false);
    setErrorCode(null);
    setAnalyzing(true);
    const id = ++analyzeId.current;
    const controller = new AbortController();
    analyzeAbort.current = controller;
    analyzeCover(file, { signal: controller.signal })
      .then((res) => {
        if (analyzeId.current !== id) return;
        setAnalysis({ presets: res.presets, payloadTypes: res.payloadTypes });
        setAnalyzing(false);
      })
      .catch((err) => {
        if (analyzeId.current !== id) return;
        setAnalyzing(false);
        const formatted = formatStegoError(err instanceof CapacityError ? err : err);
        setError(formatted.message);
        setErrorTitle(formatted.title);
        setErrorHint(formatted.actionableHint || "");
        setCanRetry(formatted.isRetryable);
        toast({ variant: "destructive", title: formatted.title, description: formatted.message });
      });
  };

  const rejectFile = (reason: string) => {
    const formatted = formatStegoError(new Error(reason));
    setError(reason);
    setErrorTitle(formatted.title);
    setErrorHint(formatted.actionableHint || "");
    setCanRetry(false);
    setErrorCode("FILE_REJECTED");
    toast({ variant: "destructive", title: formatted.title, description: reason });
  };

  const clearCover = () => {
    encodeAbort.current?.abort();
    analyzeAbort.current?.abort();
    encodeId.current += 1;
    if (cover) URL.revokeObjectURL(cover.url);
    if (payloadFile) URL.revokeObjectURL(payloadFile.url);
    setCover(null); setAnalysis(null); setAnalyzing(false); setPayloadType(null);
    setPayloadFile(null); setResult(null); setPhase("idle"); setProgress(null);
    setError(""); setErrorTitle(""); setErrorHint(""); setCanRetry(false); setErrorCode(null);
  };

  const changePayloadType = (next: PayloadType) => {
    if (next === payloadType) return;
    setPayloadType(next);
    setPayloadFile((prev) => { if (prev) URL.revokeObjectURL(prev.url); return null; });
    setResult(null);
    setPhase("idle");
    setError(""); setErrorTitle(""); setErrorHint(""); setCanRetry(false);
    setErrorCode(null);
  };

  const selectPayloadFile = (file: DropFile) => {
    setPayloadFile((prev) => { if (prev) URL.revokeObjectURL(prev.url); return file; });
    setResult(null); setPhase("idle"); setError(""); setErrorTitle(""); setErrorHint(""); setCanRetry(false); setErrorCode(null);
  };
  const clearPayloadFile = () => { if (payloadFile) URL.revokeObjectURL(payloadFile.url); setPayloadFile(null); };

  const loadEducationalWarning = async () => {
    try {
      const base = (import.meta.env.BASE_URL || "/").replace(/\/$/, "");
      const res = await fetch(`${base}/payload.html`);
      if (!res.ok) throw new Error(`Could not load payload.html (${res.status})`);
      const blob = await res.blob();
      const file = new File([blob], "payload.html", { type: "text/html" });
      const url = URL.createObjectURL(file);
      if (payloadType !== "text-file") setPayloadType("text-file");
      selectPayloadFile({ file, url, kind: "text", format: "text" });
      toast({ title: "Educational warning loaded", description: "Decode this stego image to extract and open the warning page. Clicking the PNG itself will not launch a URL." });
    } catch (err) {
      const formatted = formatStegoError(err);
      toast({ variant: "destructive", title: formatted.title, description: formatted.message });
    }
  };

  // --- Derived state -------------------------------------------------------
  const payloadTypes = cover ? payloadTypesFor(cover.kind) : [];
  const payloadSize = useMemo(() => {
    if (payloadType === "text") return new TextEncoder().encode(message).length;
    return payloadFile?.file.size ?? 0;
  }, [payloadType, message, payloadFile]);

  const hasPayload = payloadType === "text" ? message.trim().length > 0 : payloadFile != null;
  const tierIds = analysis?.presets.map((p) => p.id) ?? [];
  const tierId = unifiedPresetToTierId(DEFAULT_UNIFIED_PRESET, tierIds);
  const selectedPreset = (tierId && analysis?.presets.find((p) => p.id === tierId)) ?? null;
  const maxBytes = selectedPreset && payloadType ? selectedPreset.maxBytesForPayload[payloadType] : 0;
  // Live capacity check — recomputed on every payload change (client-side).
  const exceeds = hasPayload && !!selectedPreset && payloadSize > maxBytes;

  const running = phase === "uploading" || phase === "calculating" || phase === "embedding";
  const canEncode = !!cover && !analyzing && !!payloadType && hasPayload && !running && phase !== "done" && !!tierId && !exceeds;

  const runEncode = async () => {
    if (!cover || !payloadType || !hasPayload) return;
    if (!tierId || exceeds) return;
    // Supersede any in-flight encode; a stale response cannot overwrite state.
    encodeAbort.current?.abort();
    const controller = new AbortController();
    encodeAbort.current = controller;
    const reqId = ++encodeId.current;
    setPhase("uploading"); setProgress(null); setResult(null); setError(""); setErrorTitle(""); setErrorHint(""); setCanRetry(false); setErrorCode(null);
    try {
      const res = await runEmbed(
        {
          cover,
          payloadType,
          payloadData: { text: payloadType === "text" ? message : undefined, file: payloadFile?.file, size: payloadSize },
          password,
          preset: DEFAULT_UNIFIED_PRESET,
        },
        (p) => { if (encodeId.current === reqId) { setProgress(p); setPhase(p.stage); } },
        controller.signal,
      );
      if (encodeId.current !== reqId) return; // a newer request won — drop this result
      setResult(res);
      setPhase("done");
      toast({ title: "Embed complete", description: `${res.fileName} is ready to download.` });
    } catch (err) {
      // Ignore aborts (a newer request or a reset superseded this one).
      if (err instanceof StegoApiError && err.code === "ABORTED") return;
      if (encodeId.current !== reqId) return;
      // Clear stale success/preview/metrics state on failure.
      setResult(null);
      setProgress(null);
      setPhase("error");
      const formatted = formatStegoError(err);
      setError(formatted.message);
      setErrorTitle(formatted.title);
      setErrorHint(formatted.actionableHint || "");
      setCanRetry(formatted.isRetryable);
      setErrorCode(err instanceof StegoApiError ? err.code ?? null : null);
      toast({ variant: "destructive", title: formatted.title, description: formatted.message });
    } finally {
      if (encodeAbort.current === controller) encodeAbort.current = null;
    }
  };

  const reset = () => {
    clearCover();
    setMessage(""); setPassword("");
  };

  const downloadStego = () => {
    if (!result) return;
    const blob: Blob | undefined = result.stegoBlob;
    if (!blob) {
      toast({ title: "Download unavailable", description: "The stego file did not come back from the server." });
      return;
    }
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = result.fileName;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 5000);
  };

  const stageIndex = phase === "uploading" ? 0 : phase === "calculating" ? 1 : phase === "embedding" ? 2 : phase === "done" ? 3 : -1;

  return (
    <main className="tool-page">
      <ToolHeader
        mode="encode"
        title={<>Hide a <i>payload.</i></>}
        subline="Weave a secret message, file, or image into an ordinary image."
      />
      <div className="tool-layout">
        <div className="tool-form">
          {/* 01 — Cover file */}
          <FileDropZone
            selected={cover}
            onSelect={selectCover}
            onClear={clearCover}
            onReject={rejectFile}
            headline="Choose a cover file"
        subline="An ordinary image. JPEG/WebP/GIF covers are decoded to pixels, embedded with lossless LSB, and downloaded as PNG."
            cta="Drop an image here"
            kinds={["image"]}
            testIdPrefix="cover"
            stepNumber="01"
            inputTestId="input-cover-encode"
            previewTestId="preview-cover-encode"
          />

          {/* 02 — Payload type (options derived client-side from cover kind) */}
          {cover && (
            <div className="step-block">
              <div className="step-heading"><span className="step-number">02</span><div><h2>Choose the payload</h2><p>Image covers can hide a text message, a text file (including HTML), or another image.</p></div></div>
              {!payloadType ? (
                <p className="capacity-empty" data-testid="payload-analyzing">Reading carrier metadata…</p>
              ) : (
                <>
                  <RadioGroup className="option-grid" value={payloadType} onValueChange={(v) => changePayloadType(v as PayloadType)} data-testid="payload-type-group">
                    {payloadTypes.map((type) => {
                      const Icon = PAYLOAD_ICON[type];
                      const selected = payloadType === type;
                      return (
                        <div key={type} className={selected ? "option-card selected" : "option-card"} onClick={() => changePayloadType(type)} data-testid={`payload-type-${type}`}>
                          <RadioGroupItem value={type} id={`payload-${type}`} aria-label={getPayloadTypeLabel(type)} className="option-radio" />
                          <div className="option-body">
                            <span className="option-title"><Icon size={16} /> {getPayloadTypeLabel(type)}</span>
                            <span className="option-sub">{PAYLOAD_HINT[type]}</span>
                          </div>
                        </div>
                      );
                    })}
                  </RadioGroup>

                  {/* 03 — Payload input: textarea (text) or dropzone (file/image) */}
                  {payloadType === "text" ? (
                    <label className="field-label message-label" style={{ marginTop: 20 }}>
                      Secret message <span>{message.length} / {MAX_MESSAGE.toLocaleString()}</span>
                      <textarea value={message} maxLength={MAX_MESSAGE} onChange={(e) => setMessage(e.target.value)} placeholder="Enter your secret message here..." data-testid="input-secret-message" />
                    </label>
                  ) : (
                    <div style={{ marginTop: 8 }}>
                      <FileDropZone
                        selected={payloadFile}
                        onSelect={selectPayloadFile}
                        onClear={clearPayloadFile}
                        onReject={rejectFile}
                        headline={payloadType === "image" ? "Choose the image payload" : "Choose the text file"}
                        subline={payloadType === "image" ? "Hide one image inside the cover. Prefer a JPEG or small PNG payload — a same-size PNG often will not fit. JPEG covers become PNG after encode." : "The document you want to conceal — including an HTML warning page."}
                        cta={payloadType === "image" ? "Drop an image here" : "Drop a text file here"}
                        kinds={payloadType === "image" ? ["image"] : ["text"]}
                        testIdPrefix="payload"
                        stepNumber="03"
                        inputTestId="input-payload-encode"
                        previewTestId="preview-payload-encode"
                      />
                      {payloadType === "text-file" && (
                        <div style={{ marginTop: 12 }}>
                          <button type="button" className="button button-ghost" onClick={loadEducationalWarning} data-testid="button-educational-warning">
                            Use educational warning
                          </button>
                          <p className="form-note">
                            Hides payload.html inside the cover as a text file. The stego image still looks ordinary — Decode extracts the HTML and can open it. Clicking the PNG itself will not launch a URL.
                          </p>
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          )}

          {/* 04 — Preset & Capacity (with Skeleton loading) */}
          {cover && payloadType && (
            <div className="step-block">
              <div className="step-heading">
                <span className="step-number">04</span>
                <div>
                  <h2>Preset & Capacity</h2>
                  <p>Lossless — maximum capacity with byte-exact extraction for local, LAN and direct file copies.</p>
                </div>
              </div>

              {analyzing && !analysis ? (
                <div className="capacity-skeleton-card" aria-busy="true" aria-label="Calculating carrier capacity">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                    <Skeleton className="h-5 w-40" />
                    <Skeleton className="h-4 w-24" />
                  </div>
                  <Skeleton className="h-3 w-5/6 mb-2" />
                  <Skeleton className="h-3 w-3/4 mb-4" />
                  <div style={{ display: "flex", gap: 10 }}>
                    <Skeleton className="h-4 w-32" />
                    <Skeleton className="h-4 w-44" />
                  </div>
                </div>
              ) : (
                <>
                  <div className="option-card selected" data-testid="preset-LOSSLESS">
                    <div className="option-body">
                      <span className="option-title">
                        {getUnifiedPresetLabel(DEFAULT_UNIFIED_PRESET)}
                        <b className="option-cap">MAX CAPACITY</b>
                        {analyzing ? (
                          <span className="option-cap" data-testid={`preset-cap-${DEFAULT_UNIFIED_PRESET}`}>Checking…</span>
                        ) : (
                          <b className={exceeds ? "option-cap over" : "option-cap"} data-testid={`preset-cap-${DEFAULT_UNIFIED_PRESET}`}>
                            {formatBytes(maxBytes)}
                          </b>
                        )}
                      </span>
                      <span className="option-sub">{UNIFIED_PRESETS[0].description}</span>
                      {UNIFIED_PRESETS[0].warnings.map((w) => (
                        <span key={w} className="option-surv"><ShieldCheck size={11} /> {w}</span>
                      ))}
                      {selectedPreset && (
                        <span className="option-ber">EST. BER AFTER COMPRESSION · {(selectedPreset.expectedBer * 100).toFixed(2)}%</span>
                      )}
                    </div>
                  </div>

                  {/* Live capacity comparison */}
                  {hasPayload && selectedPreset && (
                    exceeds ? (
                      <Alert variant="destructive" className="tool-alert" data-testid="capacity-warning">
                        <TriangleAlert size={15} />
                        <AlertTitle>Payload exceeds carrier capacity</AlertTitle>
                        <AlertDescription>
                          {getPayloadTypeLabel(payloadType)} is {formatBytes(payloadSize)}, but the {selectedPreset.name} preset only fits {formatBytes(maxBytes)} (exceeds capacity by {formatBytes(payloadSize - maxBytes)}). Choose a higher-resolution cover image or reduce payload size.
                        </AlertDescription>
                      </Alert>
                    ) : (
                      <Alert className="tool-alert" data-testid="capacity-ok">
                        <Check size={15} />
                        <AlertTitle>Payload fits</AlertTitle>
                        <AlertDescription>{formatBytes(payloadSize)} of {formatBytes(maxBytes)} used on the {selectedPreset.name} preset.</AlertDescription>
                      </Alert>
                    )
                  )}
                </>
              )}
            </div>
          )}

          {/* 05 — Password */}
          {cover && (
            <div className="step-block">
              <div className="step-heading"><span className="step-number">05</span><div><h2>Encryption password</h2><p>Optional AES-256-GCM key layer for the payload.</p></div></div>
              <PasswordInput value={password} onChange={setPassword} label="Encryption password" testId="input-password-encode" placeholder="Optional — add a private key" />
            </div>
          )}

          {error && (
            <Alert variant="destructive" className="tool-alert" role="alert" data-testid="error-encode">
              <TriangleAlert size={15} />
              <AlertTitle>{errorTitle || "Encode failed"}</AlertTitle>
              <AlertDescription>
                <p>{error}{errorCode && errorCode !== "FILE_REJECTED" ? ` (${errorCode})` : ""}</p>
                {errorHint && <p className="form-hint" style={{ marginTop: 6, fontSize: "11px", opacity: 0.9 }}>Tip: {errorHint}</p>}
              </AlertDescription>
            </Alert>
          )}

          {/* Action + determinate progress + retry button */}
          {!running && phase !== "done" && (
            <div className="action-row">
              <button
                className="button button-primary action-button"
                disabled={!canEncode || running || analyzing}
                onClick={runEncode}
                aria-label="Encode payload into carrier"
                aria-busy={running}
                data-testid="button-encode"
              >
                {running ? (
                  <><span className="button-loader" /> Embedding into carrier…</>
                ) : (
                  <><LockKeyhole size={16} /> Encode payload into carrier <ArrowRight size={15} /></>
                )}
              </button>

              {(phase === "error" || error) && (cover || error) && (
                <div style={{ display: "flex", gap: 10, width: "100%", marginTop: 6 }}>
                  {canRetry && (
                    <button
                      className="button button-secondary"
                      style={{ flex: 1 }}
                      disabled={!cover || !payloadType || !hasPayload || exceeds || running}
                      onClick={runEncode}
                      aria-label="Retry encoding"
                      data-testid="button-retry-encode"
                    >
                      <RotateCw size={14} /> Retry encoding
                    </button>
                  )}
                  <button
                    className="button button-ghost reset-button"
                    style={{ flex: 1, marginTop: 0 }}
                    onClick={reset}
                    aria-label="Start over"
                    data-testid="button-reset-encode"
                  >
                    <X size={15} /> Start over
                  </button>
                </div>
              )}
            </div>
          )}
          {phase === "done" && (
            <button className="button button-ghost reset-button" onClick={reset} aria-label="Encode another file" data-testid="button-another-encode"><Plus size={15} /> Encode another file</button>
          )}
          {running && progress && (
            <div className="progress-panel" data-testid="encode-progress">
              <div className="progress-meta"><span>{progress.detail}</span><b>{progress.percent}%</b></div>
              <Progress value={progress.percent} className="instrument-progress" />
              <div className="stage-flow">
                <span className={stageIndex === 0 ? "active" : stageIndex > 0 ? "done" : ""}>UPLOADING</span>
                <span className={stageIndex === 1 ? "active" : stageIndex > 1 ? "done" : ""}>CALCULATING CAPACITY</span>
                <span className={stageIndex === 2 ? "active" : stageIndex > 2 ? "done" : ""}>EMBEDDING</span>
              </div>
            </div>
          )}
        </div>

        <aside className={phase === "done" ? "result-panel complete" : "result-panel"}>
          {phase === "done" && result && cover ? (
            <EncodeResult
              cover={cover}
              result={result}
              payloadType={payloadType}
              payloadSize={payloadSize}
              maxBytes={maxBytes}
              preset={DEFAULT_UNIFIED_PRESET}
              warningHtml={
                payloadType === "text-file" &&
                (!!payloadFile?.file.name.toLowerCase().match(/\.html?$/) ||
                  (payloadFile?.file.type ?? "").includes("html"))
              }
              onDownload={downloadStego}
            />
          ) : (
            <EmptyResult mode="encode" ready={!!cover && hasPayload} idleLabel="SELECT A COVER FILE TO BEGIN" readyLabel="READY WHEN YOU ARE" />
          )}
        </aside>
      </div>
    </main>
  );
}

function EncodeResult({
  cover, result, payloadType, payloadSize, maxBytes, preset, warningHtml, onDownload,
}: {
  cover: DropFile;
  result: EmbedResult;
  payloadType: PayloadType | null;
  payloadSize: number;
  maxBytes: number;
  preset: UnifiedPresetId;
  warningHtml?: boolean;
  onDownload: () => void;
}) {
  const presetDef = UNIFIED_PRESETS.find((p) => p.id === result.preset) ?? UNIFIED_PRESETS.find((p) => p.id === preset);
  const presetLabel = presetDef?.label ?? getUnifiedPresetLabel(preset);
  const policyLabel = presetDef?.compressionPolicyLabel ?? "DEFLATE (IF SMALLER)";
  const remaining = remainingCapacityBytes(maxBytes, payloadSize);
  return (
    <div className="success-result">
      <div className="success-mark"><Check size={18} /></div>
      <div className="eyebrow">PAYLOAD CONCEALED / 01</div>
      <h2>It is there.<br /><i>Just not visible.</i></h2>
      {warningHtml && (
        <p className="form-note" style={{ marginTop: -12, marginBottom: 20 }}>
          This file still looks like a normal image. The warning page appears only after Decode — clicking the PNG will not open a URL.
        </p>
      )}
      {cover.kind !== "text" && (
        <div className="result-image-wrap">
          <img className="result-image" src={cover.url} alt="Stego carrier preview" />
          <button className="result-image-download" onClick={onDownload} aria-label="Download stego file" title="Download stego file" data-testid="button-download-stego-overlay"><Download size={15} /></button>
        </div>
      )}
      <div className="result-stats">
        <span><small>CARRIER</small>{result.fileName}</span>
        <span><small>COVER</small>IMAGE / PNG</span>
        <span><small>PAYLOAD</small>{payloadType ? `${getPayloadTypeLabel(payloadType)} · ${formatBytes(payloadSize)}` : "—"}</span>
        <span><small>STATUS</small><b>READY TO TAKE</b></span>
      </div>
      <button className="button button-primary full-button" onClick={onDownload} data-testid="button-download-stego"><Download size={15} /> Download stego file</button>
      <TechnicalDetails
        rows={[
          { label: "PRESET", value: presetLabel },
          { label: "COMPRESSION", value: policyLabel },
          { label: "MODE", value: getEngineModeLabel(result.algorithm) },
          { label: "ALGORITHM", value: result.algorithm },
          { label: "REMAINING", value: maxBytes > 0 ? formatBytes(remaining) : "N/A" },
          { label: "CONTAINER SIZE", value: result.containerBytes != null ? formatBytes(result.containerBytes) : "N/A" },
          { label: "ALGORITHM", value: result.algorithm },
          { label: "PSNR", value: result.psnr != null ? `${result.psnr.toFixed(2)} dB` : "N/A" },
          { label: "SSIM", value: result.ssim != null ? result.ssim.toFixed(4) : "N/A" },
          { label: "BER", value: result.ber != null ? `${(result.ber * 100).toFixed(2)}%` : "N/A" },
          { label: "ENCRYPTION", value: result.encrypted ? "AES-256-GCM" : "NONE" },
          { label: "FRAMING", value: "HSTG / V2 / SHA-256 + RS ECC" },
        ]}
        note="MODE is the lossless client-side spatial engine (image_lsb): PNG/BMP/JPEG/WebP/GIF covers are rasterized, LSB-embedded, and saved as PNG in the browser. REMAINING is unused payload capacity after this embed. DEFLATE is applied inside the container only when it actually shrinks the payload; Decode reads that from the container flag."
      />
    </div>
  );
}

import { useEffect, useRef, useState } from "react";
import { ArrowRight, Plus, RotateCw, Search, TriangleAlert } from "lucide-react";
import { CartesianGrid, Line, LineChart, ReferenceLine, XAxis, YAxis } from "recharts";
import { FileDropZone, type DropFile } from "@/components/instrument/file-drop-zone";
import { ToolHeader, EmptyResult, TechnicalDetails } from "@/components/instrument/tool-chrome";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { toast } from "@/hooks/use-toast";
import {
  runAnalyze,
  type AnalyzeResponse,
  type AnalyzeVerdict,
  type NotTestedMode,
  type SequentialWsResult,
  type SuiteReport,
} from "@/lib/analyze-api";
import { StegoApiError } from "@/lib/stego-api";
import { formatStegoError, type FormattedError } from "@/lib/error-messages";

function formatScore(value: number | null | undefined, digits = 3): string {
  return typeof value === "number" && Number.isFinite(value) ? value.toFixed(digits) : "—";
}

function formatInt(value: number | null | undefined): string {
  return typeof value === "number" && Number.isFinite(value) ? Math.round(value).toLocaleString() : "—";
}

function verdictLabel(verdict: AnalyzeVerdict): string {
  if (verdict === "lsb_suspected") return "LSB SUSPECTED";
  if (verdict === "stego_suspected") return "STEGO SUSPECTED";
  if (verdict === "inconclusive") return "INCONCLUSIVE";
  return "LIKELY CLEAN";
}

function modeLabel(mode: string): string {
  switch (mode) {
    case "spatial_lsb": return "SPATIAL LSB";
    case "jpeg_dct_qim": return "JPEG DCT-QIM";
    case "link_zero_width": return "ZERO-WIDTH";
    default: return mode.replaceAll("_", " ").toUpperCase();
  }
}

function isSuspected(verdict: AnalyzeVerdict): boolean {
  return verdict === "lsb_suspected" || verdict === "stego_suspected";
}

function wsDecisionLabel(decision: SequentialWsResult["decision"]): string {
  if (decision === "suspicious") return "SUSPICIOUS";
  if (decision === "inconclusive") return "INCONCLUSIVE";
  return "CLEAN";
}

const wsChartConfig = {
  raw_score: { label: "WS z-score", color: "hsl(var(--chart-1))" },
} satisfies ChartConfig;

export default function AnalyzePage() {
  const [cover, setCover] = useState<DropFile | null>(null);
  const [text, setText] = useState("");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState<FormattedError | null>(null);
  const analyzeId = useRef(0);
  const analyzeAbort = useRef<AbortController | null>(null);
  const urlRef = useRef<string | undefined>(undefined);
  urlRef.current = cover?.url;

  useEffect(() => {
    return () => {
      analyzeAbort.current?.abort();
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    };
  }, []);

  const rejectFile = (reason: string) => {
    const formatted = formatStegoError(new Error(reason));
    setError(formatted);
    toast({ variant: "destructive", title: formatted.title, description: reason });
  };

  const selectCover = (file: DropFile) => {
    analyzeAbort.current?.abort();
    analyzeId.current += 1;
    setCover((prev) => { if (prev) URL.revokeObjectURL(prev.url); return file; });
    setResult(null);
    setError(null);
    setRunning(false);
  };

  const clearCover = () => {
    analyzeAbort.current?.abort();
    analyzeId.current += 1;
    if (cover) URL.revokeObjectURL(cover.url);
    setCover(null);
    setText("");
    setResult(null);
    setError(null);
    setRunning(false);
  };

  const canRun = (!!cover || text.trim().length > 0) && !running;

  const run = async () => {
    if (!cover && !text.trim()) return;
    analyzeAbort.current?.abort();
    const controller = new AbortController();
    analyzeAbort.current = controller;
    const reqId = ++analyzeId.current;
    setRunning(true);
    setResult(null);
    setError(null);
    try {
      const res = await runAnalyze({ file: cover?.file, text: cover ? null : text }, controller.signal);
      if (analyzeId.current !== reqId) return;
      setResult(res);
      const named = res.suspected_modes.map((mode) => modeLabel(mode.mode)).join(", ");
      toast({
        title: verdictLabel(res.verdict),
        description: isSuspected(res.verdict)
          ? `${named || "A tested mode"} was flagged. This is not proof of a specific hidden file.`
          : res.verdict === "inconclusive"
            ? "A suite ran and could not call the file. That is not clearance."
            : "No tested mode flagged. Modes listed as not tested were not checked.",
      });
    } catch (err) {
      if (err instanceof StegoApiError && err.code === "ABORTED") return;
      if (analyzeId.current !== reqId) return;
      const formatted = formatStegoError(err);
      setError(formatted);
      toast({ variant: "destructive", title: formatted.title, description: formatted.message });
    } finally {
      if (analyzeAbort.current === controller) analyzeAbort.current = null;
      if (analyzeId.current === reqId) setRunning(false);
    }
  };

  const reset = () => { clearCover(); };

  return (
    <main className="tool-page">
      <ToolHeader
        mode="analyze"
        title={<>Read the <i>carrier.</i></>}
        subline="Each file is checked with the detectors that can see that stego mode. A detection is not proof of a specific hidden file."
      />
      <div className="tool-layout">
        <div className="tool-form">
          <FileDropZone
            selected={cover}
            onSelect={selectCover}
            onClear={clearCover}
            onReject={rejectFile}
            headline="Choose a file to analyse"
            subline="An image. The server picks the suite. Paste text below if you want that checked."
            cta="Drop a file here"
            kinds={["image"]}
            testIdPrefix="analyze"
            stepNumber="01"
            inputTestId="input-cover-analyze"
            previewTestId="preview-cover-analyze"
          />

          {error && (
            <Alert variant="destructive" className="tool-alert" data-testid="error-analyze">
              <TriangleAlert size={15} />
              <AlertTitle>{error.title}</AlertTitle>
              <AlertDescription>
                <p>{error.message}</p>
                {error.actionableHint && (
                  <p className="form-hint" style={{ marginTop: 6, fontSize: "11px", opacity: 0.9 }}>
                    Tip: {error.actionableHint}
                  </p>
                )}
              </AlertDescription>
            </Alert>
          )}

          <label className="message-label">
            Or paste a link or text
            <textarea
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                setResult(null);
                setError(null);
              }}
              placeholder="A URL or a paragraph. Zero-width characters are invisible."
              data-testid="input-text-analyze"
            />
          </label>

          <Alert className="tool-alert" data-testid="analyze-disclaimer">
            <TriangleAlert size={15} />
            <AlertTitle>Honest limits</AlertTitle>
            <AlertDescription>
              Lossless images get the LSB suite (header, weighted stego, sample pairs, RS). JPEG is checked for this app's DCT-QIM frame. A magnitude gap in an ordinary JPEG is not a detection. Adaptive LSB, fortress, and STDM are not tested. A clean result only covers the modes that ran.
            </AlertDescription>
          </Alert>

          {!result && (
            <div className="action-row">
              <button
                className="button button-primary action-button"
                disabled={!canRun}
                onClick={run}
                aria-label="Run steganalysis detectors"
                aria-busy={running}
                data-testid="button-analyze"
              >
                {running ? (
                  <><span className="button-loader" /> Running detectors…</>
                ) : (
                  <><Search size={16} /> Run analysis <ArrowRight size={15} /></>
                )}
              </button>
              {error && (
                <div style={{ display: "flex", gap: 10, width: "100%", marginTop: 6 }}>
                  {error.isRetryable && (
                    <button
                      className="button button-secondary"
                      style={{ flex: 1 }}
                      disabled={(!cover && !text.trim()) || running}
                      onClick={run}
                      aria-label="Retry analysis"
                      data-testid="button-retry-analyze"
                    >
                      <RotateCw size={14} /> Retry analysis
                    </button>
                  )}
                  <button
                    className="button button-ghost reset-button"
                    style={{ flex: 1, marginTop: 0 }}
                    onClick={reset}
                    aria-label="Start over"
                    data-testid="button-reset-analyze"
                  >
                    <Plus size={15} /> Start over
                  </button>
                </div>
              )}
            </div>
          )}
          {result && (
            <button className="button button-ghost reset-button" onClick={reset} aria-label="Analyse another file" data-testid="button-another-analyze">
              <Plus size={15} /> Analyse another file
            </button>
          )}
        </div>

        <aside className={result ? "result-panel complete" : "result-panel"}>
          {result ? (
            <AnalyzeResult result={result} fileName={cover?.file.name ?? (text.trim() ? "pasted text" : "file")} />
          ) : (
            <EmptyResult mode="analyze" ready={!!cover || text.trim().length > 0} idleLabel="SELECT A FILE OR PASTE TEXT" readyLabel="READY WHEN YOU ARE" />
          )}
        </aside>
      </div>
    </main>
  );
}

function flagLabel(detected: boolean | undefined): string {
  return detected ? "FLAGGED" : "CLEAN";
}

function yesNo(value: boolean | null | undefined): string {
  return value ? "YES" : "NO";
}

function WsScoreCurve({ ws }: { ws: SequentialWsResult }) {
  const curve = ws.candidate_curve ?? [];
  if (curve.length < 2) return null;
  const data = curve.map((pt) => ({
    end: pt.end,
    raw_score: pt.raw_score,
    adj_p: pt.adjusted_p_value,
  }));
  const marker = ws.estimated_prefix_samples;
  return (
    <div className="ws-curve" data-testid="ws-score-curve">
      <div className="ws-curve-label">SEQUENTIAL WS · Z-SCORE VS PREFIX SAMPLES</div>
      <ChartContainer config={wsChartConfig} className="ws-chart">
        <LineChart data={data} margin={{ left: 4, right: 8, top: 8, bottom: 0 }}>
          <CartesianGrid vertical={false} strokeDasharray="3 3" />
          <XAxis
            dataKey="end"
            tickLine={false}
            axisLine={false}
            tickMargin={6}
            tickFormatter={(v: number) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))}
          />
          <YAxis tickLine={false} axisLine={false} width={32} tickMargin={4} />
          <ChartTooltip
            content={
              <ChartTooltipContent
                labelFormatter={(label) => `prefix ${Number(label).toLocaleString()} samples`}
              />
            }
          />
          {typeof marker === "number" && Number.isFinite(marker) ? (
            <ReferenceLine x={marker} stroke="hsl(var(--chart-2))" strokeDasharray="4 4" />
          ) : null}
          <Line
            type="monotone"
            dataKey="raw_score"
            stroke="var(--color-raw_score)"
            strokeWidth={1.5}
            dot={false}
          />
        </LineChart>
      </ChartContainer>
    </div>
  );
}

function headline(result: AnalyzeResponse) {
  if (isSuspected(result.verdict)) {
    const named = result.suspected_modes.map((mode) => modeLabel(mode.mode)).join(" · ");
    return <>{named || "A tested mode"}<br /><i>may be hiding here.</i></>;
  }
  if (result.verdict === "inconclusive") {
    return <>Not enough<br /><i>to call it.</i></>;
  }
  return <>No tested mode<br /><i>flagged.</i></>;
}

function AnalyzeResult({ result, fileName }: { result: AnalyzeResponse; fileName: string }) {
  const chi = result.chi_square;
  const spa = result.sample_pairs;
  const rs = result.rs_analysis;
  const primary = result.primary_sets;
  const ws = result.sequential_ws;
  const hstg = result.hstg_header;
  const spatial = result.media_kind === "lossless_image" && chi && spa && rs && primary && ws && hstg;
  return (
    <div className="success-result">
      <div className="success-mark"><Search size={18} /></div>
      <div className="eyebrow">STEGANALYSIS / 03</div>
      <h2>{headline(result)}</h2>
      <div className="result-stats">
        <span><small>FILE</small>{fileName}</span>
        <span><small>VERDICT</small><b>{verdictLabel(result.verdict)}</b></span>
        <span data-testid="stat-media-kind"><small>CARRIER</small>{result.media_kind.replaceAll("_", " ").toUpperCase()}</span>
        <span data-testid="stat-suspected-modes">
          <small>SUSPECTED</small>
          {result.suspected_modes.length ? result.suspected_modes.map((mode) => modeLabel(mode.mode)).join(", ") : "NONE"}
        </span>
        {spatial && (
          <>
            <span data-testid="stat-hstg-header"><small>HSTG HEADER</small>{hstg.found ? "FOUND" : "ABSENT"}</span>
            <span><small>CHI-SQUARE</small>{flagLabel(chi.detected)} · p={formatScore(chi.stego_probability)}</span>
            <span><small>SAMPLE PAIRS</small>{flagLabel(spa.detected)} · ê={formatScore(spa.estimated_payload)}</span>
            <span><small>RS ANALYSIS</small>{flagLabel(rs.detected)} · ê={formatScore(rs.estimated_payload)}</span>
            <span><small>PRIMARY SETS</small>{flagLabel(primary.detected)} · ê={formatScore(primary.estimated_payload)}</span>
            <span data-testid="stat-sequential-ws">
              <small>WEIGHTED STEGO</small>
              {flagLabel(ws.detected)} · p̂={formatScore(ws.estimated_change_rate * 2)}
            </span>
          </>
        )}
      </div>
      <SuiteList suites={result.suites} />
      {spatial ? <WsScoreCurve ws={ws} /> : null}
      <NotTestedList modes={result.not_tested} />
      <TechnicalDetails
        rows={[
          { label: "VERDICT", value: result.verdict },
          { label: "CARRIER", value: result.media_kind },
          { label: "SUSPECTED", value: result.suspected_modes.map((mode) => mode.mode).join(", ") || "NONE" },
          ...(spatial ? [
            { label: "HSTG HEADER", value: hstg.found ? "FOUND" : "ABSENT" },
            { label: "HSTG BPC", value: formatInt(hstg.bits_per_channel) },
            { label: "HSTG WRAPPER BYTES", value: formatInt(hstg.payload_bytes) },
            { label: "CHI-SQUARE DETECTED", value: yesNo(chi.detected) },
            { label: "CHI-SQUARE PREFIX", value: yesNo(chi.prefix_detected) },
            { label: "CHI-SQUARE P(STEGO)", value: formatScore(chi.stego_probability, 4) },
            { label: "CHI-SQUARE STAT", value: formatScore(chi.chi2_stat, 2) },
            { label: "SPA DETECTED", value: yesNo(spa.detected) },
            { label: "SPA EST. PAYLOAD", value: formatScore(spa.estimated_payload, 4) },
            { label: "RS DETECTED", value: yesNo(rs.detected) },
            { label: "RS EST. PAYLOAD", value: formatScore(rs.estimated_payload, 4) },
            { label: "PRIMARY SETS DETECTED", value: yesNo(primary.detected) },
            { label: "PRIMARY SETS EST. PAYLOAD", value: formatScore(primary.estimated_payload, 4) },
            { label: "WS DECISION", value: wsDecisionLabel(ws.decision) },
            { label: "WS DETECTED", value: yesNo(ws.detected) },
            { label: "WS Z-SCORE", value: formatScore(ws.score, 3) },
            { label: "WS ADJ. P", value: formatScore(ws.p_value, 4) },
            { label: "WS CHANGE RATE β", value: formatScore(ws.estimated_change_rate, 4) },
            { label: "WS PREFIX SAMPLES", value: formatInt(ws.estimated_prefix_samples) },
            { label: "WS PAYLOAD BITS", value: formatInt(ws.estimated_payload_bits) },
            { label: "WS RED p̂", value: formatScore(ws.channel_scores?.red, 3) },
            { label: "WS GREEN p̂", value: formatScore(ws.channel_scores?.green, 3) },
            { label: "WS BLUE p̂", value: formatScore(ws.channel_scores?.blue, 3) },
            { label: "WS RUNTIME MS", value: formatScore(ws.runtime_ms, 1) },
            { label: "WS VERSION", value: ws.implementation_version ?? "—" },
          ] : []),
          ...result.suites.map((suite) => ({
            label: suite.id.replaceAll("_", " ").toUpperCase(),
            value: `${suite.decision.toUpperCase()} · ${formatScore(suite.score, 4)}`,
          })),
        ]}
        note="The headline names only modes a detector is allowed to accuse. Chi-square and primary sets do not vote. Adaptive LSB, fortress, and STDM are listed as not tested. Suspected is not proof of a specific hidden file."
      />
    </div>
  );
}

function SuiteList({ suites }: { suites: SuiteReport[] }) {
  if (!suites.length) return null;
  return (
    <div className="result-stats" data-testid="suite-list">
      {suites.map((suite) => (
        <span key={suite.id} data-testid={`suite-${suite.id}`}>
          <small>{modeLabel(suite.mode)} · {suite.id.replaceAll("_", " ").toUpperCase()}</small>
          {suite.decision.toUpperCase()} · {formatScore(suite.score, 3)}
          {suite.placement ? ` · ${suite.placement}` : ""}
        </span>
      ))}
    </div>
  );
}

function NotTestedList({ modes }: { modes: NotTestedMode[] }) {
  if (!modes.length) return null;
  return (
    <div className="form-hint" data-testid="not-tested-list" style={{ marginTop: 12 }}>
      <div>NOT TESTED</div>
      <ul>
        {modes.map((mode) => (
          <li key={mode.mode}><b>{modeLabel(mode.mode)}</b> — {mode.reason}</li>
        ))}
      </ul>
    </div>
  );
}

"use client";

import { ArrowUp, ImagePlus, LoaderCircle, Mic, Square, Telescope, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "../AppProvider";
import { primeImage } from "./AuthImage";

interface Pending {
  key: string;
  preview: string;
  id: string | null; // null while uploading
}

const MAX_SIDE = 1568; // the server's limit too: bigger costs more tokens without helping

/** Shrink a photo on the device before uploading: a 50 MP phone photo becomes ~300 KB, so it
 *  uploads fast on mobile data and the Pi never has to decode the full-size image. */
async function shrink(file: File): Promise<File> {
  if (file.type === "image/gif" || file.size < 400_000) return file;
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
    const w = Math.round(bmp.width * scale);
    const h = Math.round(bmp.height * scale);
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    canvas.getContext("2d")?.drawImage(bmp, 0, 0, w, h);
    bmp.close();
    const type = file.type === "image/png" ? "image/png" : "image/jpeg"; // PNG keeps transparency
    const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, type, 0.85));
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], `image.${type === "image/png" ? "png" : "jpg"}`, { type });
  } catch {
    return file; // a format the browser can't draw (e.g. HEIC): the server handles it
  }
}

export interface SendPayload {
  text: string;
  attachments: string[];
  deepDive: boolean;
}

export function Composer({
  busy,
  onSend,
  autoFocus,
}: {
  busy: boolean;
  onSend: (p: SendPayload) => void;
  autoFocus?: boolean;
}) {
  const { t, lang, me, handleError, pushToast } = useApp();
  const [text, setText] = useState("");
  const [images, setImages] = useState<Pending[]>([]);
  const [deepDive, setDeepDive] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const recorder = useRef<MediaRecorder | null>(null);

  // Grow the textarea with its content (up to a limit).
  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  }, [text]);

  useEffect(() => {
    if (autoFocus && window.matchMedia("(pointer: fine)").matches) area.current?.focus();
  }, [autoFocus]);

  async function addFiles(files: Iterable<File>) {
    let count = images.length;
    for (const file of files) {
      if (!file.type.startsWith("image/")) continue;
      if (count >= 6) break;
      count += 1;
      const key = crypto.randomUUID();
      const preview = URL.createObjectURL(file);
      setImages((xs) => [...xs, { key, preview, id: null }]);
      try {
        const up = await api.upload(await shrink(file));
        primeImage(up.id, preview);
        setImages((xs) => xs.map((x) => (x.key === key ? { ...x, id: up.id } : x)));
      } catch (err) {
        setImages((xs) => xs.filter((x) => x.key !== key));
        if ((err as Error)?.name === "TimeoutError") pushToast({ title: t.uploadSlow });
        else handleError(err);
      }
    }
  }

  async function toggleRecording() {
    if (recording) {
      recorder.current?.stop();
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      pushToast({ title: t.micDenied });
      return;
    }
    const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"].find((m) =>
      MediaRecorder.isTypeSupported(m),
    );
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach((tr) => tr.stop());
      setRecording(false);
      const blob = new Blob(chunks, { type: (rec.mimeType || "audio/webm").split(";")[0] });
      if (blob.size < 1000) return;
      setTranscribing(true);
      try {
        const { text: heard } = await api.transcribe(blob, lang);
        if (heard) setText((cur) => (cur ? `${cur.trimEnd()} ${heard}` : heard));
        area.current?.focus();
      } catch (err) {
        handleError(err);
      } finally {
        setTranscribing(false);
      }
    };
    recorder.current = rec;
    rec.start();
    setRecording(true);
  }

  const uploading = images.some((i) => !i.id);
  const canSend = !busy && !uploading && !transcribing && text.trim().length > 0;

  function submit() {
    if (!canSend) return;
    onSend({
      text: text.trim(),
      attachments: images.map((i) => i.id!).filter(Boolean),
      deepDive,
    });
    setText("");
    setImages([]);
    setDeepDive(false);
  }

  return (
    <div
      data-tour="composer"
      className="card p-2 transition-transform focus-within:-translate-x-px focus-within:-translate-y-px"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void addFiles(e.dataTransfer.files);
      }}
    >
      {images.length ? (
        <div className="flex flex-wrap gap-2 p-2">
          {images.map((img) => (
            <div key={img.key} className="relative">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={img.preview}
                alt=""
                className={`h-16 w-16 rounded-lg border-2 border-line object-cover ${
                  img.id ? "" : "opacity-50"
                }`}
              />
              {!img.id ? (
                <LoaderCircle
                  size={18}
                  className="absolute inset-0 m-auto animate-spin text-accent"
                />
              ) : null}
              <button
                aria-label={t.removeImage}
                className="absolute -top-1.5 -right-1.5 grid h-5 w-5 place-items-center rounded-full border-2 border-line bg-red text-white"
                onClick={() => setImages((xs) => xs.filter((x) => x.key !== img.key))}
              >
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      ) : null}

      <textarea
        ref={area}
        rows={1}
        value={text}
        placeholder={transcribing ? t.transcribing : t.placeholder}
        disabled={transcribing}
        onChange={(e) => setText(e.target.value)}
        onPaste={(e) => {
          const files = Array.from(e.clipboardData.files);
          if (files.length) {
            e.preventDefault();
            void addFiles(files);
          }
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            submit();
          }
        }}
        className="block max-h-60 w-full resize-none bg-transparent px-3 py-2 text-[1rem] outline-none placeholder:text-muted"
      />

      <div className="flex items-center justify-between gap-2 px-1 pt-1">
        <div className="flex items-center gap-0.5">
          <input
            ref={fileInput}
            type="file"
            accept="image/jpeg,image/png,image/webp,image/gif"
            multiple
            hidden
            onChange={(e) => {
              if (e.target.files) void addFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <button
            className="icon-btn"
            title={t.attachImage}
            aria-label={t.attachImage}
            onClick={() => fileInput.current?.click()}
          >
            <ImagePlus size={19} />
          </button>
          <button
            className={`icon-btn ${recording ? "bg-red text-white hover:bg-red" : ""}`}
            title={recording ? t.stopRecording : t.recordVoice}
            aria-label={recording ? t.stopRecording : t.recordVoice}
            disabled={transcribing}
            onClick={() => void toggleRecording()}
          >
            {transcribing ? (
              <LoaderCircle size={19} className="animate-spin" />
            ) : recording ? (
              <Square size={17} className="animate-pulse" fill="currentColor" />
            ) : (
              <Mic size={19} />
            )}
          </button>
          {me?.role === "owner" ? (
            <button
              className={`hit-area ml-1 flex items-center gap-1.5 rounded-full border-2 border-line px-2.5 py-1 text-xs font-bold transition-colors ${
                deepDive
                  ? "bg-orange text-[#1b1714] shadow-[2px_2px_0_var(--line)]"
                  : "text-muted hover:text-ink"
              }`}
              title={t.deepDiveHint}
              aria-pressed={deepDive}
              onClick={() => setDeepDive((d) => !d)}
            >
              <Telescope size={14} />
              {t.deepDive}
            </button>
          ) : null}
        </div>
        <button
          className="grid h-10 w-10 place-items-center rounded-full border-2 border-line bg-accent text-accent-ink shadow-[2px_2px_0_var(--line)] transition-all active:translate-x-0.5 active:translate-y-0.5 active:shadow-none disabled:opacity-40 disabled:shadow-none"
          aria-label={t.send}
          disabled={!canSend}
          onClick={submit}
        >
          {busy ? <LoaderCircle size={18} className="animate-spin" /> : <ArrowUp size={19} />}
        </button>
      </div>
    </div>
  );
}

/**
 * Cecil AI API client library.
 *
 * Handles all communication with the FastAPI backend,
 * including SSE streaming for real-time task updates.
 * Includes Supabase auth token in all requests.
 */

import { createClient } from "@/lib/supabase";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

/** Get the current Supabase access token */
async function getAuthToken(): Promise<string | null> {
  try {
    const supabase = createClient();
    const { data } = await supabase.auth.getSession();
    return data.session?.access_token ?? null;
  } catch {
    return null;
  }
}

/** Build auth headers */
async function authHeaders(): Promise<Record<string, string>> {
  const token = await getAuthToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

// ── Types ──────────────────────────────────────────────────────────

export interface ExampleTask {
  name: string;
  description: string;
  task: string;
}

export interface AgentInfo {
  id: string;
  name: string;
  description: string;
  color: string;
  icon: string;
}

export interface AgentStep {
  agent: string;
  summary: string;
  tool_calls: number;
  status: string;
}

export interface TaskResult {
  output: string;
  agent_steps: AgentStep[];
  iterations: number;
  agent_outputs: Record<string, string>;
  report_html?: string;
}

export interface TaskStatusResponse {
  task_id: string;
  status: "pending" | "in_progress" | "completed" | "failed";
  progress: AgentStep[];
  result: TaskResult | null;
  error: string | null;
  created_at: string | null;
}

export interface ReportInfo {
  filename: string;
  task: string;
  created_at: string;
  type: string;
}

export interface UploadResponse {
  upload_id: string;
  filename: string;
  size: number;
  url?: string;
  type?: string;
  message: string;
}

export interface HealthResponse {
  status: string;
  version: string;
  timestamp: string;
  providers: Record<string, boolean>;
  data_providers: Record<string, boolean>;
}

export interface StreamEvent {
  type: "start" | "step" | "done" | "error";
  message?: string;
  agent?: string;
  summary?: string;
  tool_calls?: number;
  iteration?: number;
  output?: string;
  agent_steps?: AgentStep[];
  iterations?: number;
  agent_outputs?: Record<string, string>;
  report_html?: string;
}

// ── API functions ──────────────────────────────────────────────────

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const auth = await authHeaders();
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...auth, ...options?.headers },
    ...options,
  });

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(error.detail || `API error: ${res.status}`);
  }

  return res.json();
}

/** Health check */
export async function getHealth(): Promise<HealthResponse> {
  return apiFetch("/api/health");
}

/** Get example/preset tasks */
export async function getExamples(): Promise<ExampleTask[]> {
  return apiFetch("/api/examples");
}

/** Get agent information */
export async function getAgents(): Promise<AgentInfo[]> {
  return apiFetch("/api/agents");
}

/** Submit a task (synchronous, waits for completion) */
export async function submitTask(params: {
  task: string;
  max_iterations?: number;
  generate_html?: boolean;
  generate_pdf?: boolean;
  file_ids?: string[];
}): Promise<TaskStatusResponse> {
  return apiFetch("/api/task", {
    method: "POST",
    body: JSON.stringify({
      task: params.task,
      max_iterations: params.max_iterations,
      generate_html: params.generate_html ?? true,
      generate_pdf: params.generate_pdf ?? false,
      file_ids: params.file_ids ?? [],
      stream: false,
    }),
  });
}

/** Submit task with SSE streaming */
export function submitTaskStream(
  params: {
    task: string;
    max_iterations?: number;
    generate_html?: boolean;
    file_ids?: string[];
    conversation_history?: { role: string; content: string }[];
  },
  onEvent: (event: StreamEvent) => void,
  onError: (error: Error) => void,
  onComplete: () => void
): AbortController {
  const controller = new AbortController();

  (async () => {
    try {
      const auth = await authHeaders();

      const response = await fetch(`${API_BASE}/api/task/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...auth },
        body: JSON.stringify({
          task: params.task,
          max_iterations: params.max_iterations,
          generate_html: params.generate_html ?? true,
          generate_pdf: false,
          file_ids: params.file_ids ?? [],
          stream: true,
          conversation_history: params.conversation_history ?? [],
        }),
        signal: controller.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body");

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const event: StreamEvent = JSON.parse(line.slice(6));
              onEvent(event);
            } catch {
              // ignore parse errors
            }
          }
        }
      }

      onComplete();
    } catch (err: unknown) {
      if (err instanceof Error && err.name !== "AbortError") {
        onError(err);
      }
    }
  })();

  return controller;
}

/** Get task status */
export async function getTaskStatus(taskId: string): Promise<TaskStatusResponse> {
  return apiFetch(`/api/task/${taskId}`);
}

/** Upload a file */
export async function uploadFile(file: File): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const auth = await authHeaders();
  const res = await fetch(`${API_BASE}/api/upload`, {
    method: "POST",
    headers: { ...auth },
    body: formData,
  });

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(error.detail || `Upload failed: ${res.status}`);
  }

  return res.json();
}

/** Delete an uploaded file from storage */
export async function deleteUpload(uploadId: string): Promise<void> {
  await apiFetch(`/api/upload/${uploadId}`, { method: "DELETE" });
}

/** List generated reports */
export async function getReports(): Promise<ReportInfo[]> {
  return apiFetch("/api/reports");
}

/** Get report HTML content */
export async function getReportHtml(filename: string): Promise<string> {
  const auth = await authHeaders();
  const res = await fetch(`${API_BASE}/api/reports/${filename}`, {
    headers: { ...auth },
  });
  if (!res.ok) throw new Error(`Failed to fetch report: ${res.status}`);
  return res.text();
}

// ── Conversation persistence (Supabase) ─────────────────────────

export interface Conversation {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface SavedMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

/** List user conversations */
export async function getConversations(): Promise<Conversation[]> {
  return apiFetch("/api/conversations");
}

/** Create a new conversation */
export async function createConversation(title: string): Promise<Conversation> {
  return apiFetch("/api/conversations", {
    method: "POST",
    body: JSON.stringify({ title }),
  });
}

/** Get messages for a conversation */
export async function getConversationMessages(
  conversationId: string
): Promise<SavedMessage[]> {
  return apiFetch(`/api/conversations/${conversationId}/messages`);
}

/** Save a message to a conversation */
export async function saveMessage(
  conversationId: string,
  message: {
    role: "user" | "assistant" | "system";
    content: string;
    metadata?: Record<string, unknown>;
  }
): Promise<SavedMessage> {
  return apiFetch(`/api/conversations/${conversationId}/messages`, {
    method: "POST",
    body: JSON.stringify(message),
  });
}

/** Delete a conversation */
export async function deleteConversation(
  conversationId: string
): Promise<void> {
  await apiFetch(`/api/conversations/${conversationId}`, {
    method: "DELETE",
  });
}

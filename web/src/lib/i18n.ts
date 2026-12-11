import type { Lang } from "./api";

// Plain, calm wording. Keep both languages in step: TypeScript checks that
// every key exists in Spanish too.
const en = {
  tagline: "Plain-spoken investing research.",
  loading: "One moment…",

  // Offline
  offlineTitle: "Cecil is resting right now",
  offlineBody:
    "The little server that runs Cecil isn't answering. It's usually back soon - nothing you saved is lost.",
  offlineRetry: "Try again",
  offlineChecking: "Checking…",
  offlineAuto: "I'll keep checking every few seconds.",
  lostConnection: "Lost the connection to Cecil. Trying to reconnect…",

  // Auth
  signIn: "Sign in",
  welcomeBack: "Welcome back",
  signingIn: "Signing in…",
  signOut: "Sign out",
  email: "Email",
  password: "Password",
  newPassword: "New password",
  repeatPassword: "Repeat password",
  yourName: "Your name",
  language: "Language",
  inviteOnly: "Cecil is invite-only. Ask the owner for a link.",
  forgot: "Forgot your password? Ask the owner for a reset link.",
  inviteTitle: "You're invited to Cecil",
  inviteBody: "Create your account. It takes a minute.",
  createAccount: "Create account",
  creating: "Creating…",
  inviteChecking: "Checking your invite…",
  inviteInvalid: "This invite link is invalid or has expired. Ask the owner for a new one.",
  resetTitle: "Choose a new password",
  resetDone: "Password changed. You can sign in now.",
  savePassword: "Save password",
  passwordsDontMatch: "The passwords don't match.",
  passwordHint: "At least 10 characters.",
  missingToken: "This link is missing its code. Open the full link you were sent.",

  // Shell
  newChat: "New conversation",
  conversations: "Conversations",
  noConversations: "Your conversations will show up here.",
  inbox: "Inbox",
  settings: "Settings",
  admin: "Admin",
  analytics: "Analytics",
  menu: "Menu",
  rename: "Rename",
  delete: "Delete",
  confirmDelete: "Delete this conversation? This can't be undone.",

  // Chat
  greeting: (name: string) => `Hi ${name}. What's on your mind?`,
  greetingSub:
    "Ask about a company, your portfolio, or the market. I'll keep it plain and tell you what I'm unsure about.",
  suggestions: [
    "Is Costco still a good long-term business?",
    "How has the S&P 500 done this year?",
    "Compare VOO and QQQ for a 10-year hold",
    "What's a sensible way to start investing $500 a month?",
  ],
  placeholder: "Ask Cecil anything about investing…",
  send: "Send",
  attachImage: "Attach an image",
  recordVoice: "Record a voice note",
  stopRecording: "Stop recording",
  transcribing: "Listening to your note…",
  uploading: "Uploading…",
  removeImage: "Remove image",
  deepDive: "Deep dive",
  deepDiveHint: "Uses the strongest model. Slower and pricier - owner only.",
  thinking: "Thinking it through",
  showReasoning: "Show reasoning",
  hideReasoning: "Hide reasoning",
  howIWorked: "How I worked on this",
  usually: (s: number) => `usually about ${s < 60 ? `${s}s` : `${Math.round(s / 60)} min`}`,
  elapsed: (s: number) => `${s}s`,
  answerLater:
    "You can leave this page - I'll finish and put a note in your inbox when the answer is ready.",
  pickOne: "Pick one, or type your own answer.",
  notFound: "That conversation doesn't exist anymore.",
  disclaimer: "Cecil can be wrong. It's research, not personal financial advice.",
  disclaimerShort: "Research, not financial advice.",
  cost: (usd: number) => `$${usd.toFixed(usd < 0.01 ? 4 : 3)}`,
  micDenied: "I couldn't use the microphone. Check your browser's permission.",
  uploadSlow: "The image took too long to upload. Check your connection and try again.",
  somethingWrong: "Something went wrong. Please try again.",

  // Inbox
  inboxEmpty: "Nothing here yet. Alerts and finished answers will land here.",
  markAllRead: "Mark all as read",
  loadMore: "Load more",
  open: "Open",

  // Settings
  profile: "Profile",
  displayName: "Display name",
  save: "Save",
  saved: "Saved",
  budgetTitle: "This month",
  spent: "Spent",
  yourLimit: "Your limit",
  friendsMonth: "All friends this month",
  noLimit: "No limit (owner)",
  resetsOn1st: "Budgets reset on the 1st of each month.",

  // Admin
  invites: "Invite a friend",
  inviteNote: "Note (who is it for?)",
  makeInvite: "Create invite link",
  copy: "Copy",
  copied: "Copied",
  linkValid: "The link works once and expires in 14 days.",
  users: "People",
  role: "Role",
  monthlyCap: "Monthly cap",
  disabled: "Disabled",
  resetLink: "Reset link",
  usageThisMonth: "Usage this month",
  who: "Who",
  purpose: "Purpose",
  model: "Model",
  calls: "Calls",
  costCol: "Cost",
  noUsage: "No usage yet this month.",
  ownerOnly: "Only the owner can see this page.",

  justNow: "just now",
  // Today
  todayTitle: "Today",
  facundoSays: "Facundo says",
  marketPulse: "Market pulse",
  pulseAsk: (label: string) => `How is the ${label} doing today, and why?`,
  todaysIdeas: "Today's ideas",
  experimental: "experimental",
  nextStrategies: "Next days:",
  planLine: (t: number, s: number, d: number) => `Plan: +${t}% / −${s}% in ${d} trading days`,
  odds: "odds",
  oddsLong: (t: number, s: number) => `estimated chance of +${t}% before −${s}%`,
  entry: "Entry",
  target: "Target",
  stop: "Stop",
  seePlan: "See the plan",
  planAsk: (tk: string, t: number, s: number, d: number, strategy: string) =>
    `Give me the full plan for ${tk} from today's "${strategy}" strategy: entry, target +${t}%, stop -${s}%, ${d} trading days. Is it a buy today?`,
  whatMoved: "What moved today",
  gainers: "Up",
  losers: "Down",
  moverAsk: (tk: string, up: boolean) => `Why did ${tk} ${up ? "go up" : "drop"} today? Is it an opportunity?`,
  headlines: "Headlines",
  explain: "Explain it",
  newsAsk: (title: string) => `Explain this news in plain words and whether it matters for investors: "${title}"`,
  warming: "Facundo is checking the market…",
  updated: (when: string) => `Updated ${when}`,
  orAsk: "Or ask anything",
};

type Dict = typeof en;

const es: Dict = {
  tagline: "Investigación de inversiones, en palabras claras.",
  loading: "Un momento…",

  offlineTitle: "Cecil está descansando ahorita",
  offlineBody:
    "El pequeño servidor donde vive Cecil no está respondiendo. Normalmente vuelve pronto - no se pierde nada de lo que guardaste.",
  offlineRetry: "Intentar de nuevo",
  offlineChecking: "Revisando…",
  offlineAuto: "Seguiré revisando cada pocos segundos.",
  lostConnection: "Se perdió la conexión con Cecil. Reconectando…",

  signIn: "Entrar",
  welcomeBack: "Qué gusto verte",
  signingIn: "Entrando…",
  signOut: "Cerrar sesión",
  email: "Correo",
  password: "Contraseña",
  newPassword: "Nueva contraseña",
  repeatPassword: "Repite la contraseña",
  yourName: "Tu nombre",
  language: "Idioma",
  inviteOnly: "Cecil es solo por invitación. Pídele un link al dueño.",
  forgot: "¿Olvidaste tu contraseña? Pídele al dueño un link para cambiarla.",
  inviteTitle: "Te invitaron a Cecil",
  inviteBody: "Crea tu cuenta. Toma un minuto.",
  createAccount: "Crear cuenta",
  creating: "Creando…",
  inviteChecking: "Revisando tu invitación…",
  inviteInvalid: "Este link de invitación no es válido o ya expiró. Pídele uno nuevo al dueño.",
  resetTitle: "Elige una nueva contraseña",
  resetDone: "Contraseña cambiada. Ya puedes entrar.",
  savePassword: "Guardar contraseña",
  passwordsDontMatch: "Las contraseñas no coinciden.",
  passwordHint: "Al menos 10 caracteres.",
  missingToken: "A este link le falta su código. Abre el link completo que te enviaron.",

  newChat: "Nueva conversación",
  conversations: "Conversaciones",
  noConversations: "Tus conversaciones aparecerán aquí.",
  inbox: "Bandeja",
  settings: "Ajustes",
  admin: "Admin",
  analytics: "Analítica",
  menu: "Menú",
  rename: "Renombrar",
  delete: "Borrar",
  confirmDelete: "¿Borrar esta conversación? No se puede deshacer.",

  greeting: (name: string) => `Hola ${name}. ¿Qué tienes en mente?`,
  greetingSub:
    "Pregúntame sobre una empresa, tu portafolio o el mercado. Te lo explico claro y te digo de qué no estoy seguro.",
  suggestions: [
    "¿Costco sigue siendo un buen negocio a largo plazo?",
    "¿Cómo le ha ido al S&P 500 este año?",
    "Compara VOO y QQQ para mantenerlos 10 años",
    "¿Cuál es una forma sensata de empezar a invertir $500 al mes?",
  ],
  placeholder: "Pregúntale a Cecil lo que quieras sobre inversiones…",
  send: "Enviar",
  attachImage: "Adjuntar una imagen",
  recordVoice: "Grabar una nota de voz",
  stopRecording: "Detener grabación",
  transcribing: "Escuchando tu nota…",
  uploading: "Subiendo…",
  removeImage: "Quitar imagen",
  deepDive: "A fondo",
  deepDiveHint: "Usa el modelo más fuerte. Más lento y más caro - solo el dueño.",
  thinking: "Pensándolo bien",
  showReasoning: "Ver razonamiento",
  hideReasoning: "Ocultar razonamiento",
  howIWorked: "Cómo trabajé en esto",
  usually: (s: number) =>
    `normalmente unos ${s < 60 ? `${s}s` : `${Math.round(s / 60)} min`}`,
  elapsed: (s: number) => `${s}s`,
  answerLater:
    "Puedes salir de esta página - terminaré y te dejaré una nota en tu bandeja cuando esté lista.",
  pickOne: "Elige una, o escribe tu propia respuesta.",
  notFound: "Esa conversación ya no existe.",
  disclaimer: "Cecil puede equivocarse. Es investigación, no asesoría financiera personal.",
  disclaimerShort: "Investigación, no asesoría financiera.",
  cost: (usd: number) => `$${usd.toFixed(usd < 0.01 ? 4 : 3)}`,
  micDenied: "No pude usar el micrófono. Revisa el permiso de tu navegador.",
  uploadSlow: "La imagen tardó demasiado en subir. Revisa tu conexión e inténtalo de nuevo.",
  somethingWrong: "Algo salió mal. Por favor intenta de nuevo.",

  inboxEmpty: "Nada por aquí todavía. Aquí llegarán alertas y respuestas terminadas.",
  markAllRead: "Marcar todo como leído",
  loadMore: "Cargar más",
  open: "Abrir",

  profile: "Perfil",
  displayName: "Nombre",
  save: "Guardar",
  saved: "Guardado",
  budgetTitle: "Este mes",
  spent: "Gastado",
  yourLimit: "Tu límite",
  friendsMonth: "Todos los amigos este mes",
  noLimit: "Sin límite (dueño)",
  resetsOn1st: "Los presupuestos se renuevan el día 1 de cada mes.",

  invites: "Invitar a un amigo",
  inviteNote: "Nota (¿para quién es?)",
  makeInvite: "Crear link de invitación",
  copy: "Copiar",
  copied: "Copiado",
  linkValid: "El link sirve una vez y expira en 14 días.",
  users: "Personas",
  role: "Rol",
  monthlyCap: "Límite mensual",
  disabled: "Desactivado",
  resetLink: "Link de contraseña",
  usageThisMonth: "Uso este mes",
  who: "Quién",
  purpose: "Uso",
  model: "Modelo",
  calls: "Llamadas",
  costCol: "Costo",
  noUsage: "Sin uso este mes.",
  ownerOnly: "Solo el dueño puede ver esta página.",

  justNow: "justo ahora",
  todayTitle: "Hoy",
  facundoSays: "Facundo dice",
  marketPulse: "Pulso del mercado",
  pulseAsk: (label: string) => `¿Cómo va el ${label} hoy y por qué?`,
  todaysIdeas: "Las ideas de hoy",
  experimental: "experimental",
  nextStrategies: "Próximos días:",
  planLine: (t: number, s: number, d: number) => `Plan: +${t}% / −${s}% en ${d} días hábiles`,
  odds: "probabilidad",
  oddsLong: (t: number, s: number) => `probabilidad estimada de +${t}% antes que −${s}%`,
  entry: "Entrada",
  target: "Objetivo",
  stop: "Stop",
  seePlan: "Ver el plan",
  planAsk: (tk: string, t: number, s: number, d: number, strategy: string) =>
    `Dame el plan completo para ${tk} de la estrategia de hoy, "${strategy}": entrada, objetivo +${t}%, stop -${s}%, ${d} días hábiles. ¿Se compra hoy?`,
  whatMoved: "Lo que se movió hoy",
  gainers: "Suben",
  losers: "Bajan",
  moverAsk: (tk: string, up: boolean) => `¿Por qué ${up ? "subió" : "bajó"} ${tk} hoy? ¿Es una oportunidad?`,
  headlines: "Noticias",
  explain: "Explícamela",
  newsAsk: (title: string) => `Explícame esta noticia en palabras simples y si importa para los inversionistas: "${title}"`,
  warming: "Facundo está revisando el mercado…",
  updated: (when: string) => `Actualizado ${when}`,
  orAsk: "O pregunta lo que quieras",
};

export const dictionaries: Record<Lang, Dict> = { en, es };
export type { Dict };

export function guessLang(): Lang {
  if (typeof window === "undefined") return "en";
  const saved = localStorage.getItem("cecil.lang");
  if (saved === "en" || saved === "es") return saved;
  return navigator.language?.toLowerCase().startsWith("es") ? "es" : "en";
}

export function timeAgo(iso: string, lang: Lang): string {
  const hasZone = /(Z|[+-]\d\d:?\d\d)$/.test(iso);
  const then = new Date(hasZone ? iso : `${iso}Z`).getTime();
  const s = Math.max(0, Math.round((Date.now() - then) / 1000));
  if (s < 45) return dictionaries[lang].justNow;
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  if (s < 3600) return rtf.format(-Math.round(s / 60), "minute");
  if (s < 86400) return rtf.format(-Math.round(s / 3600), "hour");
  if (s < 86400 * 7) return rtf.format(-Math.round(s / 86400), "day");
  return new Date(then).toLocaleDateString(lang, { month: "short", day: "numeric" });
}

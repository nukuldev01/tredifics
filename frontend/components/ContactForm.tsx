"use client";
import { useState } from "react";
import { API_BASE } from "@/lib/categories";

type Fields = {
  name: string;
  email: string;
  phone: string;
  order_id: string;
  subject: string;
  message: string;
};

const EMPTY: Fields = {
  name: "", email: "", phone: "", order_id: "", subject: "", message: "",
};

/** Support form — messages land in admin under Content -> Support messages. */
export default function ContactForm() {
  const [form, setForm] = useState<Fields>(EMPTY);
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [error, setError] = useState("");

  const update = (k: keyof Fields) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm((f) => ({ ...f, [k]: e.target.value }));

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setState("sending");
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/content/contact/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      if (res.status === 429 || res.status === 403) {
        throw new Error("Too many messages from this connection. Please try again later or WhatsApp us.");
      }
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        const first = Object.values(data as Record<string, string[]>)[0];
        throw new Error(Array.isArray(first) ? first[0] : "Could not send. Please try again.");
      }
      setState("sent");
      setForm(EMPTY);
    } catch (err) {
      setState("error");
      setError(err instanceof Error ? err.message : "Could not send. Please try again.");
    }
  }

  if (state === "sent") {
    return (
      <div className="border border-neutral-200 p-6 bg-cream/40">
        <p className="font-medium">Thanks — your message has reached our team.</p>
        <p className="text-sm text-neutral-600 mt-1">
          We reply within one business day on the email you gave.
        </p>
        <button
          onClick={() => setState("idle")}
          className="mt-4 text-sm underline"
        >
          Send another message
        </button>
      </div>
    );
  }

  const input =
    "w-full border border-neutral-300 px-3 py-2.5 text-sm focus:outline-none focus:border-ink";

  return (
    <form onSubmit={onSubmit} className="grid sm:grid-cols-2 gap-3">
      <input required placeholder="Your name *" value={form.name} onChange={update("name")} className={input} maxLength={120} />
      <input required type="email" placeholder="Email *" value={form.email} onChange={update("email")} className={input} />
      <input placeholder="Phone / WhatsApp" value={form.phone} onChange={update("phone")} className={input} maxLength={30} />
      <input placeholder="Order number (if any)" value={form.order_id} onChange={update("order_id")} className={input} maxLength={40} />
      <input placeholder="Subject" value={form.subject} onChange={update("subject")} className={`${input} sm:col-span-2`} maxLength={200} />
      <textarea required placeholder="How can we help? *" value={form.message} onChange={update("message")} rows={5} className={`${input} sm:col-span-2`} maxLength={5000} />
      {state === "error" && (
        <p className="text-sm text-red-700 sm:col-span-2">{error}</p>
      )}
      <button
        type="submit"
        disabled={state === "sending"}
        className="sm:col-span-2 bg-ink text-white py-3 text-sm uppercase tracking-widest disabled:opacity-60"
      >
        {state === "sending" ? "Sending…" : "Send message"}
      </button>
    </form>
  );
}

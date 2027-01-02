import type { FormEvent } from "react";
import { useLogIn } from "../api/queries";
import { Button, Card, Field, INPUT, Problem } from "../components/ui";

export function LoginPage() {
  const logIn = useLogIn();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    logIn.mutate({ email: String(form.get("email")), password: String(form.get("password")) });
  }

  return (
    <main className="mx-auto max-w-sm px-4 py-16">
      <h1 className="mb-1 text-xl font-semibold">Sentinel AI</h1>
      <p className="mb-6 text-sm text-soft">
        Investigates incidents in a simulated company and asks before it repairs anything.
      </p>
      <Card>
        <form onSubmit={submit} className="space-y-4">
          <Field label="Email">
            <input name="email" type="email" autoComplete="username" required className={INPUT} />
          </Field>
          <Field label="Password">
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              className={INPUT}
            />
          </Field>
          <Problem error={logIn.error} />
          <Button type="submit" look="main" disabled={logIn.isPending} className="w-full">
            {logIn.isPending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </Card>
    </main>
  );
}

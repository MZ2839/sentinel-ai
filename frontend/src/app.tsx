import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Route, Routes } from "react-router";
import { ApiError } from "./api/client";
import { useLogOut, useMe } from "./api/queries";
import type { UserOut } from "./api/schema";
import { Button, Problem } from "./components/ui";
import { IncidentPage } from "./pages/incident";
import { IncidentsPage } from "./pages/incidents";
import { LoginPage } from "./pages/login";

export function newClient(): QueryClient {
  // A login can end at any moment. Asking who is signed in then brings back the form. After a wrong
  // password nobody was signed in, and asking would only clear the form.
  const onError = (error: Error, asked?: unknown) => {
    const loginEnded = error instanceof ApiError && error.status === 401;
    if (loginEnded && asked !== "me" && client.getQueryData(["me"]))
      client.invalidateQueries({ queryKey: ["me"] });
  };
  const client = new QueryClient({
    queryCache: new QueryCache({ onError: (error, query) => onError(error, query.queryKey[0]) }),
    mutationCache: new MutationCache({ onError: (error) => onError(error) }),
    defaultOptions: {
      queries: {
        // Asking again helps when the server is restarting. It does not help when it said no.
        retry: (count, error) =>
          count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
  return client;
}

export function App() {
  const [client] = useState(newClient);
  return (
    <QueryClientProvider client={client}>
      <SignedIn />
    </QueryClientProvider>
  );
}

function SignedIn() {
  const me = useMe();
  if (me.error instanceof ApiError && me.error.status === 401) return <LoginPage />;
  if (me.error && !me.data) {
    return (
      <main className="mx-auto max-w-md p-6">
        <Problem error={me.error} />
      </main>
    );
  }
  if (!me.data) return null;
  return (
    <>
      <Header user={me.data} />
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Routes>
          <Route index element={<IncidentsPage user={me.data} />} />
          <Route path="incidents/:id" element={<IncidentPage user={me.data} />} />
          <Route path="*" element={<p>There is no such page.</p>} />
        </Routes>
      </main>
    </>
  );
}

function Header({ user }: { user: UserOut }) {
  const logOut = useLogOut();
  return (
    <header className="border-b border-line bg-card">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
        <Link to="/" className="flex items-center gap-2 font-semibold">
          <img src="/icon.svg" alt="" className="size-6" />
          Sentinel AI
        </Link>
        <p className="text-sm text-soft">The company and its faults are simulated.</p>
        <p className="ml-auto text-sm">
          {user.name} <span className="text-soft">({user.role})</span>
        </p>
        <Button onClick={() => logOut.mutate()}>Sign out</Button>
      </div>
    </header>
  );
}

import "@fontsource-variable/bricolage-grotesque";
import "./styles.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from "react-router";
import { Home } from "./routes/Home";
import { NewRecording } from "./routes/NewRecording";
import { RecipePage } from "./routes/RecipePage";
import { RecipeLibrary } from "./routes/RecipeLibrary";
import { Measures } from "./routes/Measures";
import { fixtureEnabled, liveConfigured, localApi } from "./lib/api";

const LiveAuth = lazy(() => import("./components/LiveAuth"));

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 60_000 } },
});

function App() {
  const { pathname } = useLocation();
  const previousPath = useRef(pathname);
  const main = useRef<HTMLElement>(null);

  useEffect(() => {
    if (previousPath.current !== pathname) {
      previousPath.current = pathname;
      main.current?.focus();
      window.scrollTo(0, 0);
    }
  }, [pathname]);

  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="site-header">
        <div className="page masthead">
          <Link className="wordmark" to="/">
            <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none">
              <rect x="2" y="5" width="20" height="14" rx="3" stroke="currentColor" strokeWidth="1.6" />
              <path d="M8 5v14M16 5v14M2 12h6m8 0h6" stroke="currentColor" strokeWidth="1.6" />
              <circle cx="12" cy="12" r="1.5" fill="currentColor" />
            </svg>
            Andaaz Se
          </Link>
          <nav aria-label="Main navigation">
            {!fixtureEnabled && liveConfigured && <NavLink className="nav-link" to="/recipes">My recipes</NavLink>}
            <NavLink className="nav-link" to="/new">New recording</NavLink>
          </nav>
        </div>
      </header>
      <main id="main" className="page" tabIndex={-1} ref={main}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/new" element={<NewRecording />} />
          {!fixtureEnabled && liveConfigured && <Route path="/recipes" element={<RecipeLibrary />} />}
          {!fixtureEnabled && liveConfigured && <Route path="/measures" element={<Measures />} />}
          <Route path="/recipes/:id" element={<RecipePage />} />
          <Route path="/recipes/:id/cook" element={<RecipePage cook />} />
          <Route path="*" element={
            <section className="narrow screen">
              <h1>Page not found</h1>
              <p>Go back to the start to choose a recording or open the sample.</p>
              <Link className="button primary" to="/">Go home</Link>
            </section>
          } />
        </Routes>
      </main>
      <footer className="page site-footer">Andaaz Se <span>·</span> Recipes from family recordings</footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    <BrowserRouter>
      {!fixtureEnabled && liveConfigured && !localApi ? (
        <Suspense fallback={<p className="page screen" role="status">Opening sign-in…</p>}>
          <LiveAuth><App /></LiveAuth>
        </Suspense>
      ) : <App />}
    </BrowserRouter>
  </QueryClientProvider>,
);

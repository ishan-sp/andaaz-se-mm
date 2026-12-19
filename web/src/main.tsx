import "@fontsource-variable/anek-latin/wdth.css";
import "@fontsource-variable/anek-devanagari/wght.css";
import "./styles.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useParams } from "react-router";
import { Home } from "./routes/Home";
import { NewRecording } from "./routes/NewRecording";
import { RecipePage } from "./routes/RecipePage";
import { RecipeLibrary } from "./routes/RecipeLibrary";
import { Measures } from "./routes/Measures";
import { Icon } from "./components/Icon";
import { fixtureEnabled, isSample, liveConfigured, localApi } from "./lib/api";

const LiveAuth = lazy(() => import("./components/LiveAuth"));

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 60_000 } },
});

const signIn = !fixtureEnabled && liveConfigured && !localApi;

/** Only a person's own recordings need an account. The start page and the sample are open to everyone. */
function Private({ children }: { children: ReactNode }) {
  if (!signIn) return children;
  return (
    <Suspense fallback={<p className="screen" role="status">Opening sign-in…</p>}>
      <LiveAuth>{children}</LiveAuth>
    </Suspense>
  );
}

function AnyRecipe({ cook = false }: { cook?: boolean }) {
  const { id = "" } = useParams();
  const page = <RecipePage key={id} cook={cook} />;
  return isSample(id) ? page : <Private>{page}</Private>;
}

/** Light or dark. It follows the device until someone chooses. index.html sets a saved choice before the first paint. */
function ThemeButton() {
  const [dark, setDark] = useState(() => {
    const chosen = document.documentElement.dataset.theme;
    return chosen ? chosen === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  });
  return (
    <button type="button" className="round plain" aria-label={dark ? "Use the light theme" : "Use the dark theme"} onClick={() => {
      const apply = () => {
        document.documentElement.dataset.theme = dark ? "light" : "dark";
        try { localStorage.setItem("andaaz-theme", dark ? "light" : "dark"); } catch { /* private mode */ }
      };
      if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(apply);
      else apply();
      setDark(!dark);
    }}><Icon name={dark ? "sun" : "moon"} /></button>
  );
}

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

  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const look = () => setScrolled(scrollY > 24);
    look();
    addEventListener("scroll", look, { passive: true });
    return () => removeEventListener("scroll", look);
  }, []);
  const home = pathname === "/";

  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <header className={`site-header ${scrolled ? "scrolled" : ""}`}>
        <div className="page masthead">
          <Link className="wordmark" to="/">
            <span lang="hi" className="deva" aria-hidden="true">अंदाज़ से</span>
            <span>Andaaz Se</span>
          </Link>
          <nav aria-label="Main navigation">
            {!fixtureEnabled && liveConfigured && <NavLink className="nav-link" to="/recipes">My recipes</NavLink>}
            <NavLink className="nav-link" to={`/recipes/sample`}>Sample</NavLink>
            <NavLink className="nav-link strong" to="/new">New recording</NavLink>
            <ThemeButton />
          </nav>
        </div>
      </header>
      <main id="main" className={home ? undefined : "page"} tabIndex={-1} ref={main}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/new" element={<Private><NewRecording /></Private>} />
          {!fixtureEnabled && liveConfigured && <Route path="/recipes" element={<Private><RecipeLibrary /></Private>} />}
          {!fixtureEnabled && liveConfigured && <Route path="/measures" element={<Private><Measures /></Private>} />}
          <Route path="/recipes/:id" element={<AnyRecipe />} />
          <Route path="/recipes/:id/cook" element={<AnyRecipe cook />} />
          <Route path="*" element={
            <section className="narrow screen block">
              <h1>Page not found</h1>
              <p>Go back to the start to choose a recording or open the sample.</p>
              <Link className="button primary" to="/">Go home</Link>
            </section>
          } />
        </Routes>
      </main>
      <footer className="site-footer"><div className="jaali" aria-hidden="true" />
        <div className="page"><span lang="hi" className="deva">अंदाज़ से</span><span>By feel, by eye, by heart.</span></div></footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);

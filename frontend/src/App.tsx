import { useEffect, useState } from "react";
import { health, listApplications } from "./api";

// What the page knows about the API. It starts as checking and settles once.
type Connection =
  | { state: "checking" }
  | { state: "connected"; applications: number }
  | { state: "unreachable" };

// The starter page. It is plain on purpose. Replace it with your own work.
export default function App() {
  const [connection, setConnection] = useState<Connection>({ state: "checking" });

  // Ask the API whether it is up, then how many applications it has. After make
  // generate or make reset those are the five examples. Any application started
  // since then is counted too.
  useEffect(() => {
    // In development React runs an effect twice. Only the run still in use sets the state.
    let inUse = true;

    async function check() {
      try {
        await health();
        const list = await listApplications();
        if (inUse) setConnection({ state: "connected", applications: list.items.length });
      } catch {
        // Any failure at all is treated as the API being out of reach.
        if (inUse) setConnection({ state: "unreachable" });
      }
    }

    void check();
    return () => {
      inUse = false;
    };
  }, []);

  return (
    <main>
      <h1>Starter app</h1>

      {/* role="status" asks a screen reader to read this line out when it changes. */}
      <p role="status">
        {connection.state === "checking" && "Checking the connection to the API."}
        {connection.state === "connected" &&
          `The API is connected. It found ${connection.applications} ${
            connection.applications === 1 ? "application" : "applications"
          }.`}
        {connection.state === "connected" && connection.applications === 0 && (
          <>
            {" "}
            Run <code>make generate</code> from the repo root to add the five examples.
          </>
        )}
        {connection.state === "unreachable" && (
          <>
            The API cannot be reached. Check that <code>make dev</code> is running from the repo
            root.
          </>
        )}
      </p>

      <p>
        This is the starting point for the build. It checks that the API can be reached, and that
        is all it does.
      </p>
      <p>
        The page is styled only by the design tokens in <code>src/styles/tokens.css</code>, applied
        through the small reset in <code>src/styles/base.css</code>. There are no components and
        there is no layout. Add your own tokens in <code>src/styles/tokens.candidate.css</code>.
      </p>
      <p>
        A typed client for the API is in <code>src/api.ts</code>, with one function for each
        endpoint. The shapes it sends and returns are in <code>src/types.ts</code>.
      </p>
      <p>Replace this page with your own work.</p>
    </main>
  );
}

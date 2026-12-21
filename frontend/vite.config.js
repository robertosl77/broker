import { execSync } from "node:child_process";
import { defineConfig } from "vite";

// El commit y la hora de compilación quedan grabados en el panel para compararlos
// en la consola del navegador con lo que informa el servidor.
function git(command) {
  try {
    return execSync(command, { stdio: ["ignore", "pipe", "ignore"] }).toString().trim();
  } catch {
    return "";
  }
}

export default defineConfig({
  define: {
    __BROKER_BUILD__: JSON.stringify({
      commit: git("git rev-parse --short=8 HEAD") || "desconocida",
      dirty: git("git status --porcelain --untracked-files=no -- . ../backend").length > 0,
      builtAt: new Date().toISOString(),
    }),
  },
});

// Django writes the name into the shell; the env var covers the Vite dev server.
export function appName(): string {
  return (
    document.querySelector<HTMLMetaElement>('meta[name="app-name"]')?.content ||
    import.meta.env.VITE_APP_NAME ||
    "Docket"
  );
}

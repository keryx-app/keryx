export const AppVersion = () => {
  const version = import.meta.env.VITE_APP_VERSION ?? 'dev'

  return <span>v{version}</span>
}

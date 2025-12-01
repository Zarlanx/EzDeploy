export default function Home() {
  return (
    <div style={{padding: "40px", fontFamily: "system-ui, sans-serif", maxWidth: "800px", margin: "0 auto"}}>
      <h1 style={{color: "#333"}}>Frontend Running!</h1>
      <p>This Next.js app was auto-deployed by Autodeploy</p>
      <div style={{marginTop: "20px", padding: "20px", background: "#f5f5f5", borderRadius: "8px"}}>
        <h3>API URL:</h3>
        <code>{process.env.API_URL || process.env.BACKEND_URL || "http://backend:8000"}</code>
      </div>
    </div>
  )
}

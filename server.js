import express from "express";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const app = express();
const PORT = Number(process.env.PORT) || 3000;
const HOST = "0.0.0.0";

const indexPath = path.join(__dirname, "index.html");

app.disable("x-powered-by");

app.get("/", (_req, res) => {
  res.sendFile(indexPath);
});

app.get("/index.html", (_req, res) => {
  res.sendFile(indexPath);
});

app.listen(PORT, HOST, () => {
  console.log(`Horror Reel Maker listening on http://${HOST}:${PORT}`);
});

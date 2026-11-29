import { spawn } from "child_process";
import path from "path";
import { NextRequest, NextResponse } from "next/server";

const MAX_FILE_BYTES = 10 * 1024 * 1024; // 10 MB

/**
 * Local development / non-Vercel Node fallback for /api/process.
 * Rewritten from /api/process via next.config.ts when VERCEL is not set,
 * avoiding route conflicts with Vercel's api/process.py in production.
 */
export async function POST(request: NextRequest) {
  try {
    const formData = await request.formData();
    const file = formData.get("file") as File | null;
    const pdfUrl = formData.get("pdf_url") as string | null;

    if (!file && (!pdfUrl || pdfUrl.trim() === "")) {
      return NextResponse.json(
        { success: false, message: "Mohon pilih file atau masukkan link terlebih dahulu!" },
        { status: 400 }
      );
    }

    const inputData: Record<string, string> = {};

    if (file) {
      if (file.size > MAX_FILE_BYTES) {
        return NextResponse.json(
          { success: false, message: "Ukuran file melebihi batas maksimal 10MB." },
          { status: 400 }
        );
      }
      const buffer = Buffer.from(await file.arrayBuffer());
      inputData.file_base64 = buffer.toString("base64");
      inputData.filename = file.name;
    } else if (pdfUrl) {
      inputData.pdf_url = pdfUrl.trim();
    }

    const scriptPath = path.resolve(process.cwd(), "api", "process.py");

    const result = await new Promise<string>((resolve, reject) => {
      const proc = spawn("python", [scriptPath], {
        cwd: process.cwd(),
        env: { ...process.env, PYTHONIOENCODING: "utf-8" },
      });

      let stdout = "";
      let stderr = "";

      proc.stdout.on("data", (data: Buffer) => {
        stdout += data.toString("utf-8");
      });

      proc.stderr.on("data", (data: Buffer) => {
        stderr += data.toString("utf-8");
      });

      proc.on("close", (code: number | null) => {
        if (code === 0) {
          const jsonStart = stdout.indexOf("{");
          const jsonEnd = stdout.lastIndexOf("}");
          if (jsonStart !== -1 && jsonEnd !== -1) {
            resolve(stdout.slice(jsonStart, jsonEnd + 1));
          } else {
            resolve(stdout.trim());
          }
        } else {
          reject(new Error(`Python exited with code ${code}: ${stderr}`));
        }
      });

      proc.on("error", (err: Error) => {
        reject(new Error(`Failed to spawn Python: ${err.message}. Make sure Python is installed and in PATH.`));
      });

      proc.stdin.write(JSON.stringify(inputData));
      proc.stdin.end();
    });

    const parsed = JSON.parse(result);
    return NextResponse.json(parsed, { status: parsed.success ? 200 : 400 });
  } catch (error) {
    console.error("API error:", error);
    const message = error instanceof Error ? error.message : "Unknown error";

    if (message.includes("Failed to spawn Python") || message.includes("ENOENT")) {
      return NextResponse.json(
        {
          success: false,
          message: "Python tidak ditemukan. Pastikan Python terinstall untuk local development, atau deploy ke Vercel.",
        },
        { status: 500 }
      );
    }

    return NextResponse.json(
      { success: false, message: `Terjadi kesalahan: ${message}` },
      { status: 500 }
    );
  }
}

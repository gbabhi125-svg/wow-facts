/** The browser talks to /api/*, and Next.js forwards it to the Python backend. */
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

export default {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/:path*` }];
  },
};

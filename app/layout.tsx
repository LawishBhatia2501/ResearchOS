import "./style.css";
export const metadata = {
  title: "ResearchOS · Research workspace",
  description:
    "Plan a search, ask your documents and follow a finding back to its source.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

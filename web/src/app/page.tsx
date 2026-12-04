import { Results } from "@/components/Headline";
import { Intro, Limitations } from "@/components/Paper";
import { Simulation } from "@/components/Scenarios";
import { pageData } from "@/lib/data";

/** The whole site on one page, read like a short article: title and summary, the problem, the data, the approach,
 *  the results (the main setup), the simulation (choose a case, watch a day) and the limitations.
 *  Rendered at build time from the static export, so the text and headline numbers are in the HTML; charts and the
 *  day player load their own files in the browser. */
export default function Page() {
  const { idx, summary } = pageData();
  return (
    <div className="space-y-20">
      <Intro idx={idx} summary={summary} />
      <Results idx={idx} summary={summary} />
      <Simulation idx={idx} />
      <Limitations />
    </div>
  );
}

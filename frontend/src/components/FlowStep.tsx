import type { ReactNode } from "react";
import type { StepState } from "../utils/flowState";
import { HelpTip } from "./Tip";

/* Mot buoc trong luong dieu khien tuan tu: so thu tu + duong noi ben trai, the noi dung ben phai.
   Mau/nhap nhay theo state.tone cho biet ro buoc nao dang hoat dong; duong noi "chay" khi 2 buoc lien tiep deu hoat dong. */
export function FlowStep({ n, title, sub, tip, state, linkLive, last, children }: {
  n: number;
  title: string;
  sub?: ReactNode;
  tip: ReactNode;
  state: StepState;
  linkLive?: boolean;
  last?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={`flow-step tone-${state.tone}${last ? " flow-last" : ""}`}>
      <div className="flow-rail" aria-hidden="true">
        <span className="flow-num">{n}</span>
        <span className={`flow-line${linkLive ? " flow-line-live" : ""}`} />
      </div>
      <section className="card flow-card" aria-label={`Bước ${n}: ${title}`}>
        <HelpTip corner tip={tip} />
        <header className="flow-head">
          <h2>{title}{sub && <small>{sub}</small>}</h2>
          <span className="step-badge" role="status"><i className="dot" />{state.text}</span>
        </header>
        {state.detail && <div className="step-detail">{state.detail}</div>}
        {children}
      </section>
    </div>
  );
}

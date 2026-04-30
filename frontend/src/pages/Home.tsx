import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';

export default function Home() {
  return (
    <section className="mx-auto max-w-2xl space-y-8 py-12 text-center">
      <header className="space-y-4">
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
          HALO — dementia patient tracking & assistance
        </h1>
        <p className="text-lg text-muted-foreground">
          A calm, focused tool for caretakers to keep patients oriented, located,
          and supported through every stage of cognitive decline.
        </p>
      </header>

      <ul className="space-y-2 text-left text-base text-foreground">
        <li className="flex gap-3">
          <span aria-hidden className="text-muted-foreground">•</span>
          <span>Track patient location with anchors placed around the home.</span>
        </li>
        <li className="flex gap-3">
          <span aria-hidden className="text-muted-foreground">•</span>
          <span>Manage tags so caretakers always know what the patient is wearing or carrying.</span>
        </li>
        <li className="flex gap-3">
          <span aria-hidden className="text-muted-foreground">•</span>
          <span>Stay informed with smart notifications tuned to the patient's routine.</span>
        </li>
      </ul>

      <div className="flex flex-col items-center justify-center gap-3 sm:flex-row">
        <Button asChild size="lg">
          <Link to="/login">Log in</Link>
        </Button>
        <Button asChild size="lg" variant="outline">
          <Link to="/register">Create account</Link>
        </Button>
      </div>
    </section>
  );
}

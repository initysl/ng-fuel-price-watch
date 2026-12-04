"use client";

export default function ErrorPage({
  error,
  retry,
}: {
  error: Error & { digest?: string };
  retry: () => void;
}) {
  return (
    <section className="error-state" role="alert">
      <p className="eyebrow">Data connection issue</p>
      <h1>Price data is temporarily unavailable.</h1>
      <p className="lede">
        The dashboard couldn&apos;t load its latest readings. Check the database connection and try
        again.
      </p>
      <button className="button" onClick={retry} type="button">
        Retry
      </button>
      {error.digest && <p className="error-digest">Reference: {error.digest}</p>}
    </section>
  );
}

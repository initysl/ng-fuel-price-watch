import Link from "next/link";

export default function NotFound() {
  return (
    <>
      <h1>Page not found</h1>
      <p className="lede">
        There is no such page. Try the <Link href="/">overview</Link> or pick a state from the map.
      </p>
    </>
  );
}

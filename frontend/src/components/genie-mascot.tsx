export function GenieMascot({ className = "" }: { className?: string }) {
  return (
    <img
      className={"genie-mascot " + className}
      src="/assets/brand/genie-chef.png"
      alt=""
      aria-hidden="true"
      width={160}
      height={160}
      decoding="async"
    />
  );
}

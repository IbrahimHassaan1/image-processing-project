/// <reference types="vite/client" />

// Importing the design system for its side effects; declare its module shape so the
// strict tsconfig (no any) accepts `import "./styles.css"`.
declare module "*.css";

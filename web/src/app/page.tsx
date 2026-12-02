"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useApp } from "@/components/AppProvider";
import { Splash } from "@/components/Splash";

export default function Home() {
  const { me } = useApp();
  const router = useRouter();
  useEffect(() => {
    router.replace(me ? "/chat" : "/login");
  }, [me, router]);
  return <Splash />;
}

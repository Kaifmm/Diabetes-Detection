
import { NextRequest, NextResponse } from 'next/server';
import { decrypt } from '@/lib/auth';

const protectedRoutes = ['/dashboard', '/analytics', '/chatbot'];
const publicRoutes = ['/login', '/signup', '/'];

export async function middleware(request: NextRequest) {
  const path = request.nextUrl.pathname;
  const isProtectedRoute = protectedRoutes.some((route) => path.startsWith(route));
  const isPublicRoute = publicRoutes.includes(path);

  const sessionCookie = request.cookies.get('session')?.value;
  let session = null;
  
  if (sessionCookie) {
    try {
      session = await decrypt(sessionCookie);
    } catch (err) {
      // Invalid token, treat as logged out
      console.error('Middleware decryption error:', err);
    }
  }
  
  const isUserLoggedIn = !!session?.userId;

  if (isProtectedRoute && !isUserLoggedIn) {
    // Redirect to login if trying to access a protected route without being logged in
    return NextResponse.redirect(new URL('/login', request.nextUrl));
  }

  if (isUserLoggedIn && (path === '/login' || path === '/signup')) {
    // Redirect to dashboard if logged in user tries to access login/signup
    return NextResponse.redirect(new URL('/dashboard', request.nextUrl));
  }
  
  // Allow the request to proceed
  return NextResponse.next();
}

// See "Matching Paths" below to learn more
export const config = {
  matcher: ['/((?!api|_next/static|_next/image|favicon.ico).*)'],
};

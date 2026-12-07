// The spirals' curl, as the app draws it (blend.py: CURLS, curl_target, bend_at): a bend
// from -1 to 1 that the spiral patterns multiply their radius term by. +1 bends the arms
// clockwise going out (trailing a counterclockwise turn), 0 straightens them.
#pragma once
#include <FFGLSDK.h>
#include <algorithm>
#include <cmath>

// Same order as blend.CURLS, so OSC sends the same index to the app and the plugins.
static const std::vector< ffglqs::ParamOption::Option > kCurls = {
	{ "Follow spin", 0 }, { "Clockwise", 1 }, { "Counterclockwise", 2 },
};

// Following the spin, the arms trail behind the turn; when it reverses they ease through
// straight to the other side over kCurlSeconds, and a stopped spiral keeps the last way.
// The spin eases with them (Speed): the spiral slows, stops as the arms straighten and
// comes back the other way (blend.spin_lag).
struct Curl
{
	static constexpr double kCurlSeconds = 5.0;   // a whole reversal, -1 to 1 (blend.CURL_SECONDS)
	double bend = 1.0, to = 1.0;
	bool started = false;

	double Step( float curl, double spin, double dt )
	{
		int c = (int)( curl + 0.5f );
		if( c == 1 || ( c == 0 && spin > 0.0 ) )
			to = -1.0;
		else if( c == 2 || ( c == 0 && spin < 0.0 ) )
			to = 1.0;
		if( !started )
			bend = to;                     // opens trailing the spin, not winding round
		started = true;
		double step = 2.0 * dt / kCurlSeconds;
		bend = bend < to ? std::min( to, bend + step ) : std::max( to, bend - step );
		return bend;
	}

	// The spin to turn at now: eased while a following spiral winds round, else spin itself.
	double Speed( float curl, float pattern, double spin ) const
	{
		int p = (int)( pattern + 0.5f );
		bool spiral = p == 5 || p == 6;   // blend.CURLED: Spiral, Log spiral
		if( (int)( curl + 0.5f ) != 0 || !spiral )
			return spin;
		return spin - std::abs( spin ) * ( bend - to );
	}
};

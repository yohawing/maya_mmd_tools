#include "MmdVmdScalarFit.h"

#include <maya/MArgList.h>
#include <maya/MDoubleArray.h>

#include <algorithm>
#include <cmath>
#include <vector>

namespace {
struct Sample {
    double time, value;
    bool seed = false;
};

// Match _hermite_value's operation order. Fusing a multiply and add can change
// which sample wins a tie, and therefore which keys the artist sees.
#if defined(__clang__)
#pragma clang fp contract(off)
#endif
double hermite(const Sample& a, const Sample& b, double leftSlope, double rightSlope, double time)
{
    const double duration = b.time - a.time;
    const double u = (time - a.time) / duration;
    const double u2 = u * u;
    const double u3 = u2 * u;
    return (2.0 * u3 - 3.0 * u2 + 1.0) * a.value + (u3 - 2.0 * u2 + u) * duration * leftSlope
        + (-2.0 * u3 + 3.0 * u2) * b.value + (u3 - u2) * duration * rightSlope;
}
} // namespace

MStatus MmdVmdScalarFit::doIt(const MArgList& args)
{
    // Arguments: count, tolerance, iteration limit, times..., values..., optional seed indices...
    if (args.length() < 7) return MS::kInvalidParameter;
    MStatus status;
    const int n = args.asInt(0, &status);
    if (!status || n < 2 || n > 1000000 || args.length() < 3u + 2u * n) return MS::kInvalidParameter;
    const double tolerance = args.asDouble(1, &status);
    if (!status || !std::isfinite(tolerance) || tolerance < 0.0) return MS::kInvalidParameter;
    const int limit = args.asInt(2, &status);
    if (!status || limit < 1) return MS::kInvalidParameter;
    std::vector<Sample> samples(n);
    for (int i = 0; i < n; ++i) {
        auto& s = samples[i];
        s.time = args.asDouble(3 + i, &status);
        if (!status || !std::isfinite(s.time) || (i && s.time <= samples[i - 1].time))
            return MS::kInvalidParameter;
        s.value = args.asDouble(3 + n + i, &status);
        if (!status || !std::isfinite(s.value)) return MS::kInvalidParameter;
    }
    for (unsigned i = 3 + 2 * n; i < args.length(); ++i) {
        const int index = args.asInt(i, &status);
        if (!status || index < 0 || index >= n) return MS::kInvalidParameter;
        samples[index].seed = true;
    }

    // Slopes depend only on dense neighbours. Splitting a segment cannot change
    // a sibling, so visit only its children instead of rescanning settled keys.
    const auto slope = [&](int i) {
        const auto& a = samples[std::max(0, i - 1)];
        const auto& b = samples[std::min(n - 1, i + 1)];
        return (b.value - a.value) / (b.time - a.time);
    };
    struct Segment { int left, right, depth; };
    std::vector<Segment> pending{{0, n - 1, 0}};
    MDoubleArray result;
    result.append(0.0);
    result.append(0.0);
    while (!pending.empty()) {
        const auto seg = pending.back();
        pending.pop_back();
        const auto& a = samples[seg.left];
        const auto& b = samples[seg.right];
        const double da = slope(seg.left), db = slope(seg.right);
        double worst = 0.0, hintError = tolerance;
        int split = -1, hint = -1;
        for (int i = seg.left + 1; i < seg.right; ++i) {
            const auto& s = samples[i];
            const double error = std::abs(hermite(a, b, da, db, s.time) - s.value);
            if (error > worst) { worst = error; split = i; }
            if (s.seed && error > hintError) { hintError = error; hint = i; }
        }
        if (worst <= tolerance) {
            result[0] = std::max(result[0], worst);
            result.append(seg.right);
            continue;
        }
        // Let the reference fit resolve the final iteration's dense-key rule.
        if (seg.depth >= limit) return MS::kSuccess;
        if (hint >= 0) split = hint;
        pending.push_back({split, seg.right, seg.depth + 1});
        pending.push_back({seg.left, split, seg.depth + 1});
    }
    setResult(result);
    return MS::kSuccess;
}

#include "MmdVmdTimeCurveCommand.h"
#include "MmdVmdHex.h"

#include <maya/MArgDatabase.h>
#include <maya/MArgList.h>
#include <maya/MDoubleArray.h>
#include <maya/MStringArray.h>
#include <maya/MTimeArray.h>
#include <maya/MAngle.h>
#include <maya/MFnAnimCurve.h>
#include <maya/MGlobal.h>
#include <maya/MSelectionList.h>
#include <maya/MTime.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <exception>
#include <vector>

#include "third_party/json.hpp"

MStatus MmdVmdBakeWarp::doIt(const MArgList& args)
{
    if (args.length() < 6 || args.length() > 8) return MS::kInvalidParameter;
    MStatus status;
    const int start = args.asInt(0, &status);
    if (!status) return status;
    const int count = args.asInt(1, &status);
    if (!status || count < 1 || count > 1000000) return MS::kInvalidParameter;

    const int first = args.asInt(2, &status);
    if (!status || first < 0) return MS::kInvalidParameter;
    const int stop = args.asInt(3, &status);
    if (!status || stop <= first || stop > count) return MS::kInvalidParameter;

    MFnAnimCurve curves[4];
    const unsigned axes = args.length() - 5;
    for (unsigned i = 0; i <= axes; ++i) {
        MSelectionList selection;
        MObject node;
        status = selection.add(args.asString(i + 4));
        if (!status || selection.length() != 1 || !selection.getDependNode(0, node))
            return MS::kInvalidParameter;
        status = curves[i].setObject(node);
        if (!status) return status;
        const auto type = curves[i].animCurveType();
        if (i == 0 ? type != MFnAnimCurve::kAnimCurveTT : type != MFnAnimCurve::kAnimCurveTA)
            return MS::kInvalidParameter;
    }

    // Evaluate the time map once, clipping constant edges exactly as in Python.
    const auto unit = MTime::uiUnit();
    MTimeArray times(count, MTime());
    MTimeArray inputs(stop - first, MTime());
    for (int i = 0; i < count; ++i) {
        times[i] = MTime(double(start) + i, unit);
        if (first <= i && i < stop) {
            status = curves[0].evaluate(times[i], inputs[i - first]);
            if (!status) return status;
        }
    }

    constexpr double pi = 3.14159265358979323846;
    constexpr double tau = 2.0 * pi;
    MObject outputs[3];
    for (unsigned axis = 0; axis < axes; ++axis) {
        outputs[axis] = nodes_.createNode("animCurveTA", &status);
        if (!status) return status;
    }
    status = nodes_.doIt();
    if (!status) return status;
    MStringArray names;
    MDoubleArray values(count);
    for (unsigned axis = 0; axis < axes; ++axis) {
        auto& source = curves[axis + 1];
        const bool single = source.numKeys() == 1;
        double raw = 0.0;
        for (int i = 0; i < count; ++i) {
            if (i == 0 || (!single && i > first && i < stop)) {
                status = source.evaluate(inputs[i == 0 ? 0 : i - first], raw);
                if (!status) break;
            }
            values[i] = raw;
            if (i && !single) {
                // Match Python round() at half turns and preserve the first signed zero.
                const double delta = values[i - 1] - raw;
                values[i] += std::abs(delta) <= pi ? 0.0 : tau * std::nearbyint(delta / tau);
            }
        }
        if (!status) break;
        MFnAnimCurve baked(outputs[axis], &status);
        if (!status) break;
        status = baked.addKeys(&times, &values, MFnAnimCurve::kTangentLinear, MFnAnimCurve::kTangentLinear);
        if (!status) break;
        names.append(baked.name());
    }
    if (!status) {
        nodes_.undoIt();
        return status;
    }
    setResult(names);
    return MS::kSuccess;
}

void* MmdVmdTimeCurveCommand::creator() { return new MmdVmdTimeCurveCommand(); }

MSyntax MmdVmdTimeCurveCommand::newSyntax()
{
    MSyntax syntax;
    syntax.addFlag("-p", "-payload", MSyntax::kString);
    syntax.addFlag("-th", "-tangentHex", MSyntax::kString);
    syntax.addFlag("-v", "-version");
    syntax.enableEdit(false);
    syntax.enableQuery(false);
    return syntax;
}

MStatus MmdVmdTimeCurveCommand::doIt(const MArgList& args)
{
    MStatus status;
    MArgDatabase arguments(newSyntax(), args, &status);
    if (!status) return status;
    if (arguments.isFlagSet("-version")) {
        setResult(3);
        return MS::kSuccess;
    }
    MString payload;
    status = arguments.getFlagArgument("-payload", 0, payload);
    if (!status) return status;

    // Validate every input before editing. TT addKeys is unsupported by Maya;
    // addKey with time-valued input/output must retain an explicit undo cache.
    MObject node;
    std::vector<double> times;
    std::vector<std::array<double, 8>> segments;
    bool authorTangents = false;
    try {
        const auto request = nlohmann::json::parse(payload.asUTF8());
        const auto curve = request.at("curve").get<std::string>();
        times = request.at("times").get<std::vector<double>>();
        for (std::size_t i = 0; i < times.size(); ++i) {
            if (!std::isfinite(times[i]) || (i && times[i] < times[i - 1])) {
                MGlobal::displayError("VMD time curve requires finite, ordered times.");
                return MS::kFailure;
            }
        }
        // Packed runs contain eight native doubles each, produced in this Maya process.
        const bool packed = arguments.isFlagSet("-tangentHex");
        authorTangents = packed || request.contains("tangent_runs");
        if (packed) {
            MString hex;
            if (request.contains("tangent_runs") || !arguments.getFlagArgument("-tangentHex", 0, hex))
                return MS::kInvalidParameter;
            int length = 0;
            const auto* src = reinterpret_cast<const unsigned char*>(hex.asUTF8(length));
            constexpr auto runSize = sizeof(std::array<double, 8>);
            if (!src || length <= 0 || length % (2 * runSize)) return MS::kInvalidParameter;
            segments.resize(length / (2 * runSize));
            if (!mmdDecodeVmdHex(src, segments.data(), length / 2)) return MS::kInvalidParameter;
        } else if (authorTangents) {
            segments = request.at("tangent_runs").get<std::vector<std::array<double, 8>>>();
        }
        if (authorTangents) {
            for (const auto& segment : segments) {
                if (!std::all_of(segment.begin(), segment.end(), [](double v) { return std::isfinite(v); }) ||
                    segment[0] > segment[1] || segment[2] > segment[3] ||
                    segment[0] >= segment[2] || segment[1] >= segment[3] ||
                    !std::all_of(segment.begin(), segment.begin() + 4, [&times](double t) {
                        return std::binary_search(times.begin(), times.end(), t);
                    })) {
                    MGlobal::displayError("Invalid VMD time curve tangent segment.");
                    return MS::kFailure;
                }
            }
        }
        MSelectionList selection;
        MString name;
        name.setUTF8(curve.c_str());
        status = selection.add(name);
        if (!status) return status;
        status = selection.getDependNode(0, node);
        if (!status) return status;
    } catch (const std::exception& error) {
        MGlobal::displayError(MString("Invalid VMD time curve payload: ") + error.what());
        return MS::kFailure;
    }
    MFnAnimCurve curve(node, &status);
    if (!status) return status;
    if (curve.animCurveType() != MFnAnimCurve::kAnimCurveTT) {
        MGlobal::displayError("VMD time curve key insertion requires an animCurveTT.");
        return MS::kFailure;
    }
    changes_.setInteractive(false);
    for (unsigned int count = curve.numKeys(); count > 0; --count) {
        status = curve.remove(count - 1, &changes_);
        if (!status) {
            changes_.undoIt();
            return status;
        }
    }
    const auto unit = MTime::uiUnit();
    for (std::size_t i = 0; i < times.size(); ++i) {
        if (i && times[i] == times[i - 1]) continue;
        const MTime time(times[i], unit);
        curve.addKey(time, time, MFnAnimCurve::kTangentGlobal,
                     MFnAnimCurve::kTangentGlobal, &changes_, &status);
        if (!status) {
            status.perror("VMD TT addKey");
            changes_.undoIt();
            return status;
        }
    }
    if (authorTangents) {
        status = curve.setIsWeighted(true, &changes_);
        if (!status) { changes_.undoIt(); return status; }
        for (const auto& segment : segments) {
            for (unsigned int side = 0; side < 2; ++side) {
                const double begin = segment[side * 2], end = segment[side * 2 + 1];
                unsigned int first = 0;
                if (!curve.find(MTime(begin, unit), first, &status) || !status) {
                    changes_.undoIt();
                    return MS::kFailure;
                }
                unsigned int last = first;
                if (end != begin && (!curve.find(MTime(end, unit), last, &status) || !status)) {
                    changes_.undoIt();
                    return MS::kFailure;
                }
                const double dx = segment[4 + side * 2], dy = segment[5 + side * 2];
                const MAngle angle(std::atan2(dy, dx));
                const double weight = std::hypot(dx, dy);
                for (unsigned int index = first; index <= last; ++index) {
                    status = curve.setTangentsLocked(index, false, &changes_);
                    if (status) status = curve.setWeightsLocked(index, false, &changes_);
                    if (status) status = curve.setTangent(index, angle, weight, side == 1, &changes_, true);
                    if (!status) { changes_.undoIt(); return status; }
                }
            }
        }
    }
    applied_ = true;
    return MS::kSuccess;
}

MStatus MmdVmdTimeCurveCommand::undoIt() { return changes_.undoIt(); }
MStatus MmdVmdTimeCurveCommand::redoIt() { return changes_.redoIt(); }

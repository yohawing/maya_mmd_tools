#include "MmdVmdLocalChannels.h"
#include "MmdCoordinateUtils.h"

#include <maya/MArgList.h>
#include <maya/MDoubleArray.h>
#include <maya/MEulerRotation.h>
#include <maya/MQuaternion.h>
#include <maya/MTransformationMatrix.h>
#include <maya/MVector.h>

#include <array>
#include <cmath>
#include <vector>

MStatus MmdVmdLocalChannels::doIt(const MArgList& args)
{
    // Each bone has a parent index, bind correction and joint orientation.
    // One hex string carries the native float32 matrices. Passing every float
    // as a separate Maya argument costs more than the decomposition itself.
    if (!args.length()) return MS::kInvalidParameter;
    MStatus status;
    const int count = args.asInt(0, &status);
    if (!status || count <= 0 || count > 65536 || args.length() != 2u + 21u * count)
        return MS::kInvalidParameter;
    const MString hex = args.asString(args.length() - 1, &status);
    if (!status) return status;
    int bytesInBlock = 0;
    const auto* src = reinterpret_cast<const unsigned char*>(hex.asUTF8(bytesInBlock));
    if (!src || bytesInBlock <= 0 || bytesInBlock % (128 * count)) return MS::kInvalidParameter;
    const unsigned matrixValues = bytesInBlock / 8;
    unsigned pos = 1;
    auto readMatrix = [&](MMatrix& matrix) {
        for (unsigned i = 0; i < 16; ++i) {
            double value = args.asDouble(pos++, &status);
            if (!status || !std::isfinite(value)) return false;
            matrix(i / 4, i % 4) = value;
        }
        return true;
    };
    struct Bone {
        int parent;
        MMatrix correction, world;
        MQuaternion inverseOrient;
    };
    std::vector<Bone> bones(count);
    for (auto& bone : bones) {
        bone.parent = args.asInt(pos++, &status);
        if (!status || bone.parent < -1 || bone.parent >= count || !readMatrix(bone.correction))
            return MS::kInvalidParameter;
        double q[4];
        for (double& component : q) {
            component = args.asDouble(pos++, &status);
            if (!status || !std::isfinite(component)) return MS::kInvalidParameter;
        }
        bone.inverseOrient = MQuaternion(q[0], q[1], q[2], q[3]).inverse();
    }

    constexpr double degrees = 57.2957795130823208768;
    MDoubleArray result;
    status = result.setLength(matrixValues / 16 * 6);
    if (!status) return status;
    unsigned out = 0;
    static const auto digits = [] {
        std::array<unsigned char, 256> table;
        table.fill(0xff);
        for (int i = 0; i < 10; ++i) table['0' + i] = i;
        for (int i = 0; i < 6; ++i) table['a' + i] = 10 + i;
        return table;
    }();
    while (out < result.length()) {
        for (auto& bone : bones) {
            MMatrix raw;
            float data[16];
            auto* bytes = reinterpret_cast<unsigned char*>(data);
            for (unsigned i = 0; i < sizeof(data); ++i) {
                const auto hi = digits[*src++];
                const auto lo = digits[*src++];
                if ((hi | lo) > 15) return MS::kInvalidParameter;
                bytes[i] = static_cast<unsigned char>(hi * 16 + lo);
            }
            for (unsigned i = 0; i < 16; ++i) {
                if (!std::isfinite(data[i])) return MS::kInvalidParameter;
                raw(i / 4, i % 4) = data[i];
            }
            bone.world = bone.correction * mmdWorldToMaya(raw);
        }
        for (const auto& bone : bones) {
            const MMatrix local = bone.parent < 0 ? bone.world : bone.world * bones[bone.parent].world.inverse();
            const MTransformationMatrix transform(local);
            const MVector t = transform.getTranslation(MSpace::kTransform, &status);
            if (!status) return status;
            const auto e = (transform.rotation() * bone.inverseOrient).asEulerRotation();
            result[out++] = t.x;
            result[out++] = t.y;
            result[out++] = t.z;
            result[out++] = e.x * degrees;
            result[out++] = e.y * degrees;
            result[out++] = e.z * degrees;
        }
    }
    setResult(result);
    return MS::kSuccess;
}

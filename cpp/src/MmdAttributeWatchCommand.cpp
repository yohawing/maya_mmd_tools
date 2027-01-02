#include "MmdAttributeWatchCommand.h"

#include <maya/MArgList.h>
#include <maya/MCallbackIdArray.h>
#include <maya/MNodeMessage.h>
#include <maya/MSelectionList.h>
#include <maya/MUuid.h>

#include <atomic>
#include <map>
#include <memory>

namespace {

struct Watch {
    std::atomic<bool> edited{false};
    MCallbackIdArray callbacks;

    ~Watch() { MMessage::removeCallbacks(callbacks); }
};

std::map<int, std::unique_ptr<Watch>> watches;
int lastId = 0;

constexpr int kEdits = MNodeMessage::kAttributeAdded | MNodeMessage::kAttributeArrayAdded |
    MNodeMessage::kAttributeArrayRemoved | MNodeMessage::kAttributeRemoved | MNodeMessage::kAttributeRenamed |
    MNodeMessage::kAttributeSet | MNodeMessage::kConnectionBroken | MNodeMessage::kConnectionMade;

void attributeChanged(MNodeMessage::AttributeMessage message, MPlug&, MPlug&, void* watch)
{
    const int edits = message & kEdits;
    // Evaluation can add an incoming array element by itself.
    const bool evaluated = edits == MNodeMessage::kAttributeArrayAdded && (message & MNodeMessage::kIncomingDirection);
    if (edits && !evaluated) static_cast<Watch*>(watch)->edited = true;
}

}  // namespace

void MmdAttributeWatchCommand::stopAll()
{
    watches.clear();
}

MStatus MmdAttributeWatchCommand::doIt(const MArgList& args)
{
    MStatus status;
    const MString action = args.asString(0, &status);
    if (!status) return status;

    if (action == "start") {
        auto watch = std::make_unique<Watch>();
        for (unsigned i = 1; i < args.length(); ++i) {
            MSelectionList selection;
            MObject node;
            status = selection.add(MUuid(args.asString(i)));
            if (!status || selection.length() != 1 || !selection.getDependNode(0, node))
                return MS::kInvalidParameter;
            const MCallbackId id =
                MNodeMessage::addAttributeChangedCallback(node, attributeChanged, watch.get(), &status);
            if (!status) return status;
            watch->callbacks.append(id);
        }
        watches[++lastId] = std::move(watch);
        setResult(lastId);
        return MS::kSuccess;
    }

    const auto found = watches.find(args.asInt(1, &status));
    if (!status || found == watches.end()) return MS::kInvalidParameter;
    if (action == "edited") {
        setResult(found->second->edited.load());
    } else if (action == "stop") {
        watches.erase(found);
    } else {
        return MS::kInvalidParameter;
    }
    return MS::kSuccess;
}

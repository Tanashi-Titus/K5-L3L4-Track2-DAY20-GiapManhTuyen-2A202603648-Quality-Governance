package orders_authz

import rego.v1

default allow := false

allow if {
    input.principal != null
    input.principal.principal_id == input.request.principal_id
    input.principal.role == "agent"
    input.request.action == "read"
    input.request.resource == "orders_agent"
    input.principal.region in {"NORTH", "CENTRAL", "SOUTH"}
    input.request.region == input.principal.region
}

reason := "UNKNOWN_PRINCIPAL" if { object.get(input, "principal", null) == null }
reason := "UNKNOWN_PRINCIPAL" if { input.principal != null; input.principal.principal_id != input.request.principal_id }
reason := "ROLE_DENIED" if { input.principal != null; input.principal.principal_id == input.request.principal_id; input.principal.role != "agent" }
reason := "ACTION_DENIED" if { input.principal != null; input.principal.principal_id == input.request.principal_id; input.principal.role == "agent"; input.request.action != "read" }
reason := "RESOURCE_DENIED" if { input.principal != null; input.principal.principal_id == input.request.principal_id; input.principal.role == "agent"; input.request.action == "read"; input.request.resource != "orders_agent" }
reason := "REGION_DENIED" if { input.principal != null; input.principal.principal_id == input.request.principal_id; input.principal.role == "agent"; input.request.action == "read"; input.request.resource == "orders_agent"; not input.principal.region in {"NORTH", "CENTRAL", "SOUTH"} }
reason := "REGION_DENIED" if { input.principal != null; input.principal.principal_id == input.request.principal_id; input.principal.role == "agent"; input.request.action == "read"; input.request.resource == "orders_agent"; input.principal.region in {"NORTH", "CENTRAL", "SOUTH"}; input.request.region != input.principal.region }
reason := "ALLOW_REGION" if { allow }

decision := {"allow": true, "reason": reason, "region": input.principal.region} if { allow }
decision := {"allow": false, "reason": reason} if { not allow }

region := input.principal.region if { allow }

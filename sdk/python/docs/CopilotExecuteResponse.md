# CopilotExecuteResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**certificate** | [**CertificateRead**](CertificateRead.md) |  | [optional] 
**deleted_id** | **int** | Set only for delete kinds: the id of the deleted resource. | [optional] 
**deleted_name** | **str** | Set only for delete kinds: the resource&#39;s name (or maintenance title) at deletion time. | [optional] 
**escalation_policy** | [**EscalationPolicyRead**](EscalationPolicyRead.md) |  | [optional] 
**fallback** | **bool** |  | 
**fallback_reason** | **str** |  | [optional] 
**heartbeat** | [**HeartbeatRead**](HeartbeatRead.md) |  | [optional] 
**incident_comment** | [**IncidentCommentRead**](IncidentCommentRead.md) |  | [optional] 
**kind** | **str** |  | 
**maintenance_window** | [**MaintenanceWindowRead**](MaintenanceWindowRead.md) |  | [optional] 
**monitor** | [**MonitorRead**](MonitorRead.md) |  | [optional] 
**monitor_dependency** | [**MonitorDependencyRead**](MonitorDependencyRead.md) | Set only for &#x60;create_monitor_dependency&#x60;: the created edge. | [optional] 
**oncall_schedule** | [**ScheduleRead**](ScheduleRead.md) |  | [optional] 
**query** | **str** |  | [optional] 
**route** | **str** |  | [optional] 
**routing_rule** | [**RoutingRuleRead**](RoutingRuleRead.md) |  | [optional] 
**runbook** | [**RunbookRead**](RunbookRead.md) |  | [optional] 
**service** | [**ServiceRead**](ServiceRead.md) |  | [optional] 
**silence** | [**SilenceRow**](SilenceRow.md) |  | [optional] 
**sla_policy** | [**SlaPolicyRow**](SlaPolicyRow.md) |  | [optional] 
**slo** | [**SloRead**](SloRead.md) |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.copilot_execute_response import CopilotExecuteResponse

# TODO update the JSON string below
json = "{}"
# create an instance of CopilotExecuteResponse from a JSON string
copilot_execute_response_instance = CopilotExecuteResponse.from_json(json)
# print the JSON string representation of the object
print(CopilotExecuteResponse.to_json())

# convert the object into a dict
copilot_execute_response_dict = copilot_execute_response_instance.to_dict()
# create an instance of CopilotExecuteResponse from a dict
copilot_execute_response_from_dict = CopilotExecuteResponse.from_dict(copilot_execute_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



# CertificateCheckRequest

Observed snapshot for ``record-check`` — every field optional.  A bare ``{}`` just stamps ``last_checked_at`` and recomputes ``status`` from the stored ``expires_at``; provided fields overwrite the stored snapshot (an explicit ``null`` clears that column).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**expires_at** | **datetime** |  | [optional] 
**issuer** | **str** |  | [optional] 
**subject** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.certificate_check_request import CertificateCheckRequest

# TODO update the JSON string below
json = "{}"
# create an instance of CertificateCheckRequest from a JSON string
certificate_check_request_instance = CertificateCheckRequest.from_json(json)
# print the JSON string representation of the object
print(CertificateCheckRequest.to_json())

# convert the object into a dict
certificate_check_request_dict = certificate_check_request_instance.to_dict()
# create an instance of CertificateCheckRequest from a dict
certificate_check_request_from_dict = CertificateCheckRequest.from_dict(certificate_check_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


